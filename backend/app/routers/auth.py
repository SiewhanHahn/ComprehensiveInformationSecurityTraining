import logging
from datetime import timedelta
from functools import lru_cache
from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from redis.exceptions import RedisError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..config import get_settings
from ..db import get_db, get_redis
from ..deps import CurrentUser, client_ip, get_current_user, get_session_id, request_id
from ..models import Role, User, UserRole
from ..schemas import AuthResponse, AuthUser, LoginRequest, MeResponse
from ..security import hash_password, new_csrf_token, new_session_id, verify_password
from ..services.audit import add_audit
from ..session import create_session, delete_session

router = APIRouter()
logger = logging.getLogger("backend.api")


@lru_cache
def _dummy_password_hash() -> str:
    # 未知用户也做一次等价 Argon2 校验，抹平登录时序差异（防用户名枚举）
    return hash_password("dummy-timing-equalizer")


def _audit(db: Session, request: Request, action: str, result: str, actor_id=None, actor_role=None, reason=None):
    # 只追加，不提交；各分支末尾统一 commit，使账号状态变更与审计同事务
    add_audit(
        db,
        action=action,
        resource_type="auth",
        result=result,
        actor_id=actor_id,
        actor_role=actor_role,
        reason=reason,
        request_id=request_id(request),
        ip_address=client_ip(request),
    )


def _deny(db: Session, request: Request, code: str, reason: str, actor_id: int | None = None) -> NoReturn:
    # 失败也要留痕：连同失败计数/锁定状态一起提交后再拒绝
    _audit(db, request, "LOGIN_FAILED", "DENIED", actor_id=actor_id, reason=reason)
    db.commit()
    raise HTTPException(status_code=401, detail=code)


def _ip_rate_key(ip: str) -> str:
    return f"login:fail:{ip}"


def _ip_inflight_key(ip: str) -> str:
    return f"login:inflight:{ip}"


_ACQUIRE_IP_SLOT_LUA = """
local fail = tonumber(redis.call('GET', KEYS[1]) or '0')
local limit = tonumber(ARGV[1])
if fail >= limit then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[2]), 'NX')
    return 0
end
local inflight = redis.call('INCR', KEYS[2])
redis.call('EXPIRE', KEYS[2], tonumber(ARGV[3]))
if fail + inflight > limit then
    local rem = redis.call('DECR', KEYS[2])
    if rem <= 0 then
        redis.call('DEL', KEYS[2])
    end
    return 0
end
return 1
"""

_RELEASE_IP_SLOT_LUA = """
local rem = redis.call('DECR', KEYS[1])
if rem <= 0 then
    redis.call('DEL', KEYS[1])
end
return rem
"""


def _acquire_ip_slot(ip: str | None) -> bool:
    """原子预占来源 IP 剩余登录预算，防并发突发同时跨过密码校验门槛。"""
    if not ip:
        return True
    settings = get_settings()
    redis = get_redis()
    acquired = redis.eval(
        _ACQUIRE_IP_SLOT_LUA,
        2,
        _ip_rate_key(ip),
        _ip_inflight_key(ip),
        settings.ip_login_attempts,
        settings.ip_lockout_seconds,
        30,
    )
    return bool(int(acquired))


def _release_ip_slot(ip: str | None) -> None:
    if not ip:
        return
    try:
        get_redis().eval(_RELEASE_IP_SLOT_LUA, 1, _ip_inflight_key(ip))
    except RedisError:
        logger.warning("释放登录并发槽位失败 ip=%s", ip, exc_info=True)


_RECORD_IP_FAILURE_LUA = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
else
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]), 'NX')
end
return count
"""


def _record_ip_failure(ip: str | None) -> None:
    """登录失败时原子递增来源 IP 的固定窗口失败计数，并自愈缺失 TTL 的遗留键。"""
    if not ip:
        return
    get_redis().eval(
        _RECORD_IP_FAILURE_LUA,
        1,
        _ip_rate_key(ip),
        get_settings().ip_lockout_seconds,
    )


def _set_cookies(response: Response, session_id: str, csrf_token: str) -> None:
    settings = get_settings()
    # 会话 Cookie 不设 max_age（浏览器会话级）；服务端由 Redis 空闲 TTL + 绝对 TTL 控制
    common = dict(samesite=settings.cookie_samesite, secure=settings.cookie_secure, path="/")
    response.set_cookie(settings.session_cookie_name, session_id, httponly=True, **common)
    # 供前端 JS 读取的 CSRF token（非 HttpOnly），刷新页面后仍可回退恢复
    response.set_cookie(settings.csrf_cookie_name, csrf_token, httponly=False, **common)


def _clear_cookies(response: Response) -> None:
    settings = get_settings()
    for name in (settings.session_cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(name, path="/", samesite=settings.cookie_samesite, secure=settings.cookie_secure)


@router.post("/auth/login", response_model=AuthResponse)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not _acquire_ip_slot(ip):
        raise HTTPException(status_code=429, detail="LOGIN_RATE_LIMITED")

    try:
        settings = get_settings()
        user = db.scalar(select(User).where(User.username == body.username))
        if user is None:
            verify_password(body.password, _dummy_password_hash())
            _record_ip_failure(ip)
            _deny(db, request, "INVALID_CREDENTIALS", "unknown user")

        # 已存在用户一律先校验密码，抹平锁定/停用/错误密码之间的时序差异，也不泄露账号状态
        if not verify_password(body.password, user.password_hash):
            # 原子自增：读改写会让并发的失败请求互相覆盖，账号锁定阈值可被并发绕过
            db.execute(
                update(User)
                .where(User.id == user.id)
                .values(failed_login_count=User.failed_login_count + 1)
                .execution_options(synchronize_session=False)
            )
            db.flush()
            # 用加锁读拿最新计数：db.refresh 在 REPEATABLE READ 下是快照读，
            # 看不到并发失败请求已提交的累加值，突发请求就会各自看到 1 而没有一个人触发锁定
            current_count = db.execute(
                select(User.failed_login_count).where(User.id == user.id).with_for_update()
            ).scalar_one()
            user.failed_login_count = current_count
            if current_count >= settings.max_login_attempts:
                user.locked_until = utcnow() + timedelta(seconds=settings.lockout_seconds)
                user.failed_login_count = 0
            _record_ip_failure(ip)
            _deny(db, request, "INVALID_CREDENTIALS", "bad password", actor_id=user.id)

        # 密码正确后才区分状态：锁定仍返回统一失败；停用才单独提示（密码已证明本人）。
        # 这里必须用加锁读拿最新状态：前面的普通 SELECT 在 REPEATABLE READ 下是快照，
        # 并发请求刚提交的锁定/停用看不到；成功分支还会把 locked_until 清空。
        # 锁会一直持有到本次 commit，避免读完之后又被并发锁定。
        locked_until, is_active = db.execute(
            select(User.locked_until, User.is_active).where(User.id == user.id).with_for_update()
        ).one()
        user.locked_until = locked_until
        user.is_active = is_active
        if locked_until is not None and locked_until > utcnow():
            _record_ip_failure(ip)
            _deny(db, request, "INVALID_CREDENTIALS", "locked", actor_id=user.id)
        if not is_active:
            _deny(db, request, "ACCOUNT_DISABLED", "disabled", actor_id=user.id)

        user.failed_login_count = 0
        user.locked_until = None
        # 仅对 UserRole 加行锁（锁序 User -> UserRole，与 users.py 一致）再按主键读 Role.code，避免 AB-BA 死锁
        role_ids = list(
            db.scalars(
                select(UserRole.role_id)
                .where(UserRole.user_id == user.id)
                .with_for_update()
            ).all()
        )
        roles = (
            list(
                db.scalars(
                    select(Role.code)
                    .where(Role.id.in_(role_ids))
                    .order_by(Role.code)
                ).all()
            )
            if role_ids
            else []
        )
        old_session_id = get_session_id(request)
        session_id = new_session_id()
        csrf_token = new_csrf_token()
        _audit(db, request, "LOGIN_SUCCESS", "SUCCESS", actor_id=user.id, actor_role=",".join(roles) or None)
        create_session(session_id, user.id, roles, csrf_token)
        try:
            db.commit()
        except BaseException:
            try:
                delete_session(session_id)
            except Exception:
                logger.warning("登录提交失败后回滚 Redis 会话失败 session_id=%s", session_id, exc_info=True)
            raise
        if old_session_id and old_session_id != session_id:
            try:
                delete_session(old_session_id)
            except Exception:
                pass
        # 不清空 IP 失败计数：只要持有一个有效账号，就能在每轮猜测之间登录一次把自己的
        # 额度重置掉，per-IP 限速等于失效。账号级计数仍然在成功时清零，正常用户不受影响；
        # IP 计数按 ip_lockout_seconds 窗口自然过期。

        _set_cookies(response, session_id, csrf_token)
        return AuthResponse(
            user=AuthUser(id=user.id, username=user.username, display_name=user.display_name, roles=roles),
            csrf_token=csrf_token,
        )
    finally:
        _release_ip_slot(ip)


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    session_id = get_session_id(request)
    if session_id:
        delete_session(session_id)
    _clear_cookies(response)
    _audit(db, request, "LOGOUT", "SUCCESS", actor_id=current.id, actor_role=",".join(current.roles))
    db.commit()
    return {"status": "ok"}


@router.get("/auth/me", response_model=MeResponse)
def me(current: CurrentUser = Depends(get_current_user)):
    return MeResponse(
        user=AuthUser(id=current.id, username=current.username, display_name=current.display_name, roles=current.roles)
    )
