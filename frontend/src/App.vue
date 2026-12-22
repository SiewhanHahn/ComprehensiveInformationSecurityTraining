<!--
  Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
  版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.
-->
<template>
  <div
    class="app-shell"
    :class="{
      'app-shell--guest': !auth.user,
      'app-shell--sidebar-collapsed': sidebarCollapsed
    }"
  >
    <a class="skip-link" href="#main-content">跳到主要内容</a>

    <template v-if="auth.user">
      <div
        v-if="menuOpen"
        class="sidebar-backdrop"
        aria-hidden="true"
        @click="menuOpen = false"
      ></div>

      <aside
        id="main-nav"
        class="sidebar"
        :class="{ 'is-open': menuOpen }"
        aria-label="主导航"
      >
        <div class="sidebar-header">
          <router-link class="brand" to="/" aria-label="返回总览">
            <span class="brand-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none">
                <path
                  d="M12 3.5c2.9 3.9 5.5 6.9 5.5 10.2a5.5 5.5 0 1 1-11 0c0-3.3 2.6-6.3 5.5-10.2Z"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linejoin="round"
                />
                <path
                  d="M9.7 14.3a2.6 2.6 0 0 0 2.6 2.3"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                />
              </svg>
            </span>
            <span class="brand-text">
              <span class="brand-title">气象预警</span>
              <span class="brand-sub">多源融合决策支持</span>
            </span>
          </router-link>

          <button
            class="icon-btn sidebar-close"
            type="button"
            aria-label="关闭侧边栏"
            @click="menuOpen = false"
          >
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path
                d="M6 6l12 12M18 6 6 18"
                stroke="currentColor"
                stroke-width="1.7"
                stroke-linecap="round"
              />
            </svg>
          </button>
        </div>

        <nav class="sidebar-nav" aria-label="功能分区">
          <div v-for="group in navGroups" :key="group.label" class="sidebar-group">
            <div v-if="group.children" class="sidebar-group-label">{{ group.label }}</div>

            <router-link
              v-if="!group.children"
              :to="group.path"
              class="sidebar-link"
              :class="{ 'is-active': isActive(group.path) }"
              :aria-current="isActive(group.path) ? 'page' : undefined"
            >
              <svg class="sidebar-link-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  v-for="(d, idx) in navIconPaths(group.path)"
                  :key="idx"
                  :d="d"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              <span class="sidebar-link-label">{{ group.label }}</span>
            </router-link>

            <template v-else>
              <router-link
                v-for="child in group.children"
                :key="child.path"
                :to="child.path"
                class="sidebar-link"
                :class="{ 'is-active': isActive(child.path) }"
                :aria-current="isActive(child.path) ? 'page' : undefined"
              >
                <svg class="sidebar-link-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    v-for="(d, idx) in navIconPaths(child.path)"
                    :key="idx"
                    :d="d"
                    stroke="currentColor"
                    stroke-width="1.6"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
                <span class="sidebar-link-label">{{ child.label }}</span>
                <span
                  v-if="child.path === '/notifications' && unread"
                  class="sidebar-badge"
                  :aria-label="`${unread} 条未读`"
                >
                  {{ unread > 99 ? '99+' : unread }}
                </span>
              </router-link>
            </template>
          </div>
        </nav>
      </aside>
    </template>

    <div class="app-main-wrap">
      <header v-if="auth.user" class="topbar">
        <div class="topbar-inner">
          <div class="topbar-leading">
            <button
              class="icon-btn"
              type="button"
              aria-label="切换侧边栏"
              aria-controls="main-nav"
              :aria-expanded="menuOpen || !sidebarCollapsed"
              @click="toggleSidebar"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <rect x="3.5" y="4.5" width="17" height="15" rx="3" stroke="currentColor" stroke-width="1.6" />
                <path d="M9.5 4.5v15" stroke="currentColor" stroke-width="1.6" />
              </svg>
            </button>

            <div class="topbar-context" aria-label="当前位置">
              <template v-if="currentBreadcrumb.group">
                <span class="topbar-group">{{ currentBreadcrumb.group }}</span>
                <span class="topbar-sep" aria-hidden="true">/</span>
              </template>
              <span class="topbar-current">{{ currentBreadcrumb.label }}</span>
            </div>
          </div>

          <div class="user-area">
            <button
              class="appearance-btn"
              type="button"
              :title="`外观模式：${appearanceText}（点击切换）`"
              :aria-label="`外观模式：${appearanceText}，点击切换`"
              @click="toggleAppearance"
            >
              <svg v-if="appearanceMode === 'light'" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="1.6" />
                <path
                  d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                />
              </svg>
              <svg v-else-if="appearanceMode === 'dark'" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M19.5 14.5A7.5 7.5 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10Z"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linejoin="round"
                />
              </svg>
              <svg v-else viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <circle cx="12" cy="12" r="8.5" stroke="currentColor" stroke-width="1.6" />
                <path d="M12 3.5v17a8.5 8.5 0 0 0 0-17Z" fill="currentColor" />
              </svg>
              <span class="appearance-label">{{ appearanceText }}</span>
            </button>

            <router-link
              class="topbar-bell"
              to="/notifications"
              :aria-label="unread ? `通知中心，${unread} 条未读` : '通知中心'"
              :aria-current="route.path === '/notifications' ? 'page' : undefined"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M12 3a5.5 5.5 0 0 0-5.5 5.5v3.2L5 15h14l-1.5-3.3V8.5A5.5 5.5 0 0 0 12 3Z"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linejoin="round"
                />
                <path
                  d="M9.8 18a2.2 2.2 0 0 0 4.4 0"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                />
              </svg>
              <span v-if="unread" class="topbar-bell-badge">{{ unread > 99 ? '99+' : unread }}</span>
            </router-link>

            <div class="user-chip">
              <span class="avatar" aria-hidden="true">{{ avatarText }}</span>
              <span class="user-meta">
                <span class="user-name">{{ auth.user.display_name || auth.user.username }}</span>
                <span class="role-tag">{{ rolesText }}</span>
              </span>
            </div>
            <button class="btn btn-ghost btn-sm" type="button" @click="logout">退出</button>
          </div>
        </div>
      </header>

      <main id="main-content" class="app-main">
        <RouterView v-slot="{ Component, route: currentRoute }">
          <Transition name="page" mode="out-in">
            <component :is="Component" :key="currentRoute.path" />
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { auth } from './auth'
import { apiFetch } from './api'
import { notificationState, refreshUnread, resetUnread } from './notifications'
import { roleLabel } from './ui/labels'
import {
  appearance,
  appearanceModeLabel,
  cycleAppearanceMode,
  initAppearance
} from './ui/appearance'

const router = useRouter()
const route = useRoute()
const menuOpen = ref(false)
const sidebarCollapsed = ref(false)
const unread = computed(() => notificationState.unread)

const appearanceMode = computed(() =>
  typeof appearance?.mode === 'string' ? appearance.mode : 'auto'
)
const appearanceText = computed(() => {
  const text = appearanceModeLabel(appearanceMode.value)
  return typeof text === 'string' && text ? text : '自动'
})

function toggleAppearance() {
  cycleAppearanceMode()
}

function toggleSidebar() {
  if (typeof window !== 'undefined' && window.innerWidth <= 1024) {
    menuOpen.value = !menuOpen.value
  } else {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }
}

function onKeydown(e) {
  if (e.key === 'Escape' && menuOpen.value) {
    menuOpen.value = false
  }
}

function syncUnread() {
  if (auth.user) {
    refreshUnread()
  } else {
    resetUnread()
  }
}

function onVisibilityChange() {
  if (document.visibilityState === 'visible') syncUnread()
}

// 不做定时轮询：/notifications/unread-count 同样走 get_current_user，会刷新会话空闲 TTL，
// 定时轮询等于让人离开后会话永不过期。只挂在用户真实操作（登录、切页、切回标签页）上。
onMounted(() => {
  initAppearance()
  syncUnread()
  document.addEventListener('visibilitychange', onVisibilityChange)
  document.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  document.removeEventListener('visibilitychange', onVisibilityChange)
  document.removeEventListener('keydown', onKeydown)
})

let loggingOut = false

watch(
  () => auth.user,
  (user) => {
    syncUnread()
    if (!user && !loggingOut && auth.ready && !route.meta?.public && route.path !== '/login') {
      router.replace(
        route.fullPath && route.fullPath !== '/'
          ? { path: '/login', query: { redirect: route.fullPath } }
          : '/login'
      )
    }
  }
)

const navGroups = computed(() => {
  const groups = [
    { label: '总览', path: '/' },
    { label: '实时预报', path: '/live' },
    {
      label: '数据',
      path: '/monitor',
      children: [
        { path: '/monitor', label: '监测' },
        { path: '/replay', label: '历史回放' },
        { path: '/metrics', label: '指标对比' }
      ]
    },
    {
      label: '预警',
      path: '/warnings',
      children: [
        { path: '/warnings', label: '预警管理' },
        ...(auth.hasAnyRole('REVIEWER', 'ADMIN') ? [{ path: '/review', label: '审核' }] : []),
        ...(auth.hasAnyRole('ANALYST', 'REVIEWER', 'ADMIN') ? [{ path: '/tasks', label: '任务看板' }] : []),
        { path: '/hazards', label: '灾种' },
        { path: '/notifications', label: '通知中心' }
      ]
    }
  ]
  if (auth.hasRole('ADMIN')) {
    groups.push({
      label: '管理',
      path: '/audit',
      children: [
        { path: '/audit', label: '审计' },
        { path: '/users', label: '用户管理' }
      ]
    })
  }
  return groups
})

const currentBreadcrumb = computed(() => {
  for (const g of navGroups.value) {
    if (!g.children && isActive(g.path)) {
      return { group: '', label: g.label }
    }
    if (g.children) {
      const match = g.children.find((c) => isActive(c.path))
      if (match) return { group: g.label, label: match.label }
    }
  }
  return { group: '', label: '气象预警' }
})

const NAV_ICONS = {
  '/': ['M4 13h6v7H4z', 'M14 4h6v16h-6z', 'M4 4h6v5H4z'],
  '/live': ['M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1', 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z'],
  '/monitor': ['M4 12h3.5l2.5-5.5 4 11 2.5-5.5H20'],
  '/replay': ['M3.5 12a8.5 8.5 0 1 0 2.5-6', 'M3.5 4.5v3.5H7', 'M12 7.5v4.5l3 1.8'],
  '/metrics': ['M4 19h16', 'M7 15v-4', 'M12 15V7', 'M17 15v-6'],
  '/warnings': ['M12 3.5 2.8 19.5h18.4L12 3.5Z', 'M12 9.5v4.5', 'M12 17h.01'],
  '/review': ['M9 12l2 2 4-4', 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z'],
  '/tasks': ['M9 6h11', 'M9 12h11', 'M9 18h11', 'M4 6h1', 'M4 12h1', 'M4 18h1'],
  '/hazards': ['M6.5 17.5a4.5 4.5 0 0 1-.4-8.9A5.5 5.5 0 0 1 17 7.8a3.8 3.8 0 0 1 .5 7.6', 'M10 19l-1 2M14 19l-1 2'],
  '/notifications': ['M12 3.5a5.5 5.5 0 0 0-5.5 5.5v3.2L5 15.5h14l-1.5-3.3V9A5.5 5.5 0 0 0 12 3.5Z', 'M9.8 18.5a2.2 2.2 0 0 0 4.4 0'],
  '/audit': ['M12 3.5 5 6.5v5.5c0 4.6 3 8.1 7 9.5 4-1.4 7-4.9 7-9.5V6.5l-7-3Z', 'M9.5 12l1.8 1.8 3.4-3.6'],
  '/users': ['M16 20v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 4 18.5V20', 'M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z', 'M19 8v6M16 11h6']
}

function navIconPaths(path) {
  return NAV_ICONS[path] || ['M12 6v12M6 12h12']
}

const rolesText = computed(() =>
  (auth.user?.roles || []).map(roleLabel).join(' / ')
)

const avatarText = computed(() => {
  const name = auth.user?.display_name || auth.user?.username || ''
  return name.slice(0, 1).toUpperCase()
})

function isActive(path) {
  if (path === '/') return route.path === '/'
  return route.path === path || route.path.startsWith(path + '/')
}

watch(
  () => route.path,
  () => {
    menuOpen.value = false
    // 页面切换时顺手刷新未读数（/notifications 不在 60 秒 GET 缓存白名单内）
    syncUnread()
  }
)

async function logout() {
  menuOpen.value = false
  loggingOut = true
  try {
    try {
      await apiFetch('/auth/logout', { method: 'POST' })
    } catch (e) {}
    auth.clear()
    await router.push('/login')
  } finally {
    loggingOut = false
  }
}
</script>
