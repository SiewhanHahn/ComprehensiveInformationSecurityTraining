import assert from 'node:assert/strict'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.resolve(__dirname, '..')
const FRONTEND = path.join(ROOT, 'frontend')

const requireFromFrontend = createRequire(path.join(FRONTEND, 'package.json'))
const sfc = requireFromFrontend('@vue/compiler-sfc')
const vueRuntime = requireFromFrontend('vue')
const { renderToString } = requireFromFrontend('vue/server-renderer')

function compileVueTemplate(relPath) {
  const fullPath = path.join(FRONTEND, relPath)
  const source = fs.readFileSync(fullPath, 'utf-8')
  const { descriptor } = sfc.parse(source, { filename: fullPath })
  const compiled = sfc.compileTemplate({
    source: descriptor.template.content,
    filename: fullPath,
    id: `test-${path.basename(relPath)}`,
    compilerOptions: {
      isCustomElement: (tag) => tag === 'router-link',
    },
  })
  assert.equal(compiled.errors.length, 0, `Template compile errors: ${compiled.errors.join('; ')}`)
  const code = compiled.code
    .replace(/import\s*\{([^}]+)\}\s*from\s*"vue"/g, (_, names) => `const { ${names.replace(/\s+as\s+/g, ': ')} } = vueRuntime`)
    .replace(/export function render\(/, 'return function render(')
  return new Function('vueRuntime', code)(vueRuntime)
}

test('WarningDetail.vue does not crash when taskError is set and currentTask is null', async () => {
  const render = compileVueTemplate('src/views/WarningDetail.vue')
  const stub = { template: '<div><slot /></div>' }
  const app = vueRuntime.createSSRApp({
    data() {
      return {
        loading: false,
        w: {
          public_id: 'abc123def456ghi789jkl01234',
          hazard_type: 'RAINSTORM',
          status: 'PUBLISHED',
          title: '测试预警',
          area_text: '长沙市',
          impact_text: '',
          reasoning_text: '达到阈值',
          city_code: 'CHANGSHA',
          valid_date: '2024-03-27',
          fused_mm: 29.625,
          risk_level: 'YELLOW',
          created_by: 'analyst_demo',
          dataset_version: '2026-09-30.2',
          models: [],
          baseline_mm: null,
          proxy_label_mm: null,
        },
        error: '',
        notice: '',
        busy: false,
        comment: '',
        feedbackStatus: 'RECEIVED',
        feedbackContent: '',
        isMine: false,
        canUseTasks: true,
        taskError: '响应任务接口超时',
        currentTask: null,
        canActOnTask: false,
        taskNote: '',
        taskBusy: null,
        withdrawOpen: false,
        feedbacks: [],
        stages: [],
        modelBarOption: {},
        auth: {
          user: { username: 'reviewer_demo', roles: ['REVIEWER'] },
          hasAnyRole: () => true,
          hasRole: () => false,
        },
        act: () => {},
        actOnTask: () => {},
        hazardLabel: (v) => v,
        cityName: (v) => v,
        formatDate: (v) => v,
        formatDateTime: (v) => v,
        shortId: (v) => v,
      }
    },
    render,
  })
  app.component('ClosedLoopStepper', stub)
  app.component('StatusBadge', stub)
  app.component('EmptyState', stub)
  app.component('ChartPanel', stub)

  const html = await renderToString(app)
  assert.match(html, /响应任务加载失败：响应任务接口超时/)
  assert.doesNotMatch(html, /尚未派发任务/)
})

function instantiateSetupScript(relPath, moduleMocks = {}, setupOptions = {}) {
  const fullPath = path.join(FRONTEND, relPath)
  const source = fs.readFileSync(fullPath, 'utf-8')
  const { descriptor } = sfc.parse(source, { filename: fullPath })
  const compiled = sfc.compileScript(descriptor, {
    id: `test-${path.basename(relPath)}`,
    inlineTemplate: false,
  })
  const mountedHooks = []
  const unmountedHooks = []
  const stubComp = { template: '<div><slot /></div>' }
  const vueMock = {
    ...vueRuntime,
    onMounted: (fn) => mountedHooks.push(fn),
    onUnmounted: (fn) => unmountedHooks.push(fn),
  }

  let code = compiled.content
  let idx = 0
  const modArgs = []
  const resolveMock = (spec) => {
    if (spec === 'vue') return vueMock
    if (spec in moduleMocks) return moduleMocks[spec]
    if (spec.endsWith('.vue')) return stubComp
    return new Proxy({}, { get: (_, prop) => (typeof prop === 'string' ? () => {} : undefined) })
  }

  code = code.replace(/^import\s+\{([\s\S]*?)\}\s+from\s+['"]([^'"]+)['"][^\S\r\n]*;?/gm, (_, names, spec) => {
    const argName = `__mod_${idx++}`
    modArgs.push([argName, resolveMock(spec)])
    const mapped = names
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .map((s) => s.replace(/\s+as\s+/g, ': '))
      .join(', ')
    return `const { ${mapped} } = ${argName};`
  })
  code = code.replace(/^import\s+\*\s+as\s+([A-Za-z0-9_$]+)\s+from\s+['"]([^'"]+)['"][^\S\r\n]*;?/gm, (_, name, spec) => {
    const argName = `__mod_${idx++}`
    modArgs.push([argName, resolveMock(spec)])
    return `const ${name} = ${argName};`
  })
  code = code.replace(/^import\s+([A-Za-z0-9_$]+)\s+from\s+['"]([^'"]+)['"][^\S\r\n]*;?/gm, (_, name, spec) => {
    const argName = `__mod_${idx++}`
    const mock = resolveMock(spec)
    modArgs.push([argName, mock?.default ?? mock])
    return `const ${name} = ${argName};`
  })
  code = code.replace(/export default\s+/, 'return ')

  const fn = new Function(...modArgs.map(([k]) => k), code)
  const componentDef = fn(...modArgs.map(([, v]) => v))
  const scope = vueRuntime.effectScope()
  const exposed = scope.run(() =>
    componentDef.setup(setupOptions.props || {}, {
      expose: () => {},
      emit: setupOptions.emit || (() => {}),
    })
  )
  return { exposed, scope, mountedHooks, unmountedHooks }
}

test('Notifications.vue allows REVIEWER to open withdrawn warnings and hides /tasks link from VIEWER', async () => {
  const viewerAuth = vueRuntime.reactive({
    user: { username: 'viewer_demo', roles: ['VIEWER'] },
    hasRole: (r) => viewerAuth.user.roles.includes(r),
    hasAnyRole: (...roles) => roles.some((r) => viewerAuth.user.roles.includes(r)),
  })
  const notifMocks = (authObj) => ({
    '../auth': { auth: authObj },
    '../api': { apiFetch: async () => [] },
    '../notifications': { notificationState: vueRuntime.reactive({ unread: 0 }), refreshUnread: async () => {} },
    '../ui/labels': { HAZARD_TYPE: { RAINSTORM: '暴雨' }, formatDateTime: (v) => String(v || '') },
  })

  // 1) VIEWER cannot open /tasks from response_task notifications
  const viewerRender = compileVueTemplate('src/views/Notifications.vue')
  const { exposed: viewerSetup, scope: viewerScope } = instantiateSetupScript(
    'src/views/Notifications.vue',
    notifMocks(viewerAuth),
  )
  try {
    viewerSetup.items.value = [
      {
        id: 1,
        kind: 'TASK_ASSIGNED',
        title: '响应任务已派发',
        body: '请处理',
        resource_type: 'response_task',
        resource_id: 'task-1',
        read_at: null,
        created_at: '2024-03-27T00:00:00Z',
      },
      {
        id: 2,
        kind: 'WARNING_PUBLISHED',
        title: '预警已发布',
        body: '暴雨预警',
        resource_type: 'warning',
        resource_id: 'warn-withdrawn',
        read_at: null,
        created_at: '2024-03-27T00:01:00Z',
      },
      {
        id: 3,
        kind: 'WARNING_WITHDRAWN',
        title: '预警已撤回',
        body: '已撤回',
        resource_type: 'warning',
        resource_id: 'warn-withdrawn',
        read_at: null,
        created_at: '2024-03-27T00:02:00Z',
      },
    ]
    assert.equal(viewerSetup.canOpenWarning(viewerSetup.items.value[1]), false)

    const stub = { template: '<div><slot /></div>' }
    const viewerApp = vueRuntime.createSSRApp({ setup: () => ({ ...viewerSetup }), render: viewerRender })
    viewerApp.component('EmptyState', stub)
    viewerApp.component('PaginationBar', stub)
    viewerApp.component('StatusBadge', stub)
    viewerApp.component('TableSkeleton', stub)
    const viewerHtml = await renderToString(viewerApp)
    assert.doesNotMatch(viewerHtml, /查看任务/)
  } finally {
    viewerScope.stop()
  }

  // 2) REVIEWER must still be able to open withdrawn warnings and response_task links
  const reviewerAuth = vueRuntime.reactive({
    user: { username: 'reviewer_demo', roles: ['REVIEWER'] },
    hasRole: (r) => reviewerAuth.user.roles.includes(r),
    hasAnyRole: (...roles) => roles.some((r) => reviewerAuth.user.roles.includes(r)),
  })
  const { exposed: reviewerSetup, scope: reviewerScope } = instantiateSetupScript(
    'src/views/Notifications.vue',
    notifMocks(reviewerAuth),
  )
  try {
    reviewerSetup.items.value = [
      { id: 1, kind: 'WARNING_PUBLISHED', resource_type: 'warning', resource_id: 'warn-withdrawn' },
      { id: 2, kind: 'WARNING_WITHDRAWN', resource_type: 'warning', resource_id: 'warn-withdrawn' },
    ]
    assert.equal(reviewerSetup.canOpenWarning(reviewerSetup.items.value[0]), true)
    assert.equal(reviewerSetup.canOpenWarning(reviewerSetup.items.value[1]), true)
  } finally {
    reviewerScope.stop()
  }
})

test('App.vue redirects to /login?redirect=... when session clears, and Login.vue honors safe redirect', async () => {
  const authObj = vueRuntime.reactive({
    user: { username: 'analyst_demo', roles: ['ANALYST'] },
    ready: true,
    csrf: 'c',
    clear() {
      this.user = null
      this.csrf = ''
      this.ready = true
    },
    set(user, csrf) {
      this.user = user
      this.csrf = csrf || ''
      this.ready = true
    },
    hasRole: (r) => Boolean(authObj.user?.roles?.includes(r)),
    hasAnyRole: (...roles) => roles.some((r) => authObj.hasRole(r)),
  })
  const replaced = []
  const pushed = []
  const routeMock = vueRuntime.reactive({ path: '/warnings', fullPath: '/warnings?status=DRAFT', meta: {}, query: {} })
  const routerMock = {
    replace: (loc) => replaced.push(loc),
    push: (loc) => pushed.push(loc),
  }

  const { scope: appScope } = instantiateSetupScript('src/App.vue', {
    'vue-router': { useRoute: () => routeMock, useRouter: () => routerMock },
    './auth': { auth: authObj },
    './api': { apiFetch: async () => ({}) },
    './notifications': {
      notificationState: vueRuntime.reactive({ unread: 0 }),
      refreshUnread: async () => {},
      resetUnread: () => {},
    },
    './ui/labels': { roleLabel: (r) => r },
  })
  try {
    authObj.clear()
    await vueRuntime.nextTick()
    assert.equal(replaced.length, 1)
    assert.deepEqual(replaced[0], { path: '/login', query: { redirect: '/warnings?status=DRAFT' } })
  } finally {
    appScope.stop()
  }

  // Login.vue redirect honoring + open-redirect protection
  routeMock.path = '/login'
  routeMock.fullPath = '/login?redirect=%2Ftasks'
  routeMock.query = { redirect: '/tasks' }
  const { exposed: loginOk, scope: loginOkScope } = instantiateSetupScript('src/views/Login.vue', {
    'vue-router': { useRoute: () => routeMock, useRouter: () => routerMock },
    '../auth': { auth: authObj },
    '../api': { apiFetch: async () => ({ user: { username: 'u', roles: ['ANALYST'] }, csrf_token: 'tok' }) },
  })
  try {
    await loginOk.submit()
    assert.equal(pushed.at(-1), '/tasks')
  } finally {
    loginOkScope.stop()
  }

  routeMock.query = { redirect: '//evil.example/phish' }
  const { exposed: loginEvil, scope: loginEvilScope } = instantiateSetupScript('src/views/Login.vue', {
    'vue-router': { useRoute: () => routeMock, useRouter: () => routerMock },
    '../auth': { auth: authObj },
    '../api': { apiFetch: async () => ({ user: { username: 'u', roles: ['ANALYST'] }, csrf_token: 'tok' }) },
  })
  try {
    await loginEvil.submit()
    assert.equal(pushed.at(-1), '/')
  } finally {
    loginEvilScope.stop()
  }
})

test('Replay.vue hides draft link without risk_level & uses result threshold; Warnings.vue invalidates/refreshes stale preview', async () => {
  const fullReplay = path.join(FRONTEND, 'src/views/Replay.vue')
  const replaySrc = fs.readFileSync(fullReplay, 'utf-8')
  const { descriptor } = sfc.parse(replaySrc, { filename: fullReplay })
  const compiled = sfc.compileTemplate({
    source: descriptor.template.content,
    filename: fullReplay,
    id: 'test-replay-components',
    compilerOptions: { isCustomElement: () => false },
  })
  assert.equal(compiled.errors.length, 0)
  const renderReplay = new Function(
    'vueRuntime',
    compiled.code
      .replace(/import\s*\{([^}]+)\}\s*from\s*"vue"/g, (_, names) => `const { ${names.replace(/\s+as\s+/g, ': ')} } = vueRuntime`)
      .replace(/export function render\(/, 'return function render('),
  )(vueRuntime)

  const makeReplayApp = (result, thresholdVal = 'STORM') => {
    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({
      data() {
        return {
          cities: [{ code: 'CHANGSHA', name: '长沙' }],
          city: 'CHANGSHA',
          date: '2024-03-27',
          threshold: thresholdVal,
          loading: false,
          error: '',
          result,
          replayStages: [],
          modelBarOption: {},
          modelRadarOption: {},
          auth: { hasAnyRole: () => true },
          load: () => {},
        }
      },
      render: renderReplay,
    })
    app.component('router-link', { props: ['to'], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' })
    app.component('StatusBadge', stub)
    app.component('ReplayTrial', stub)
    app.component('ClosedLoopStepper', stub)
    app.component('ChartPanel', stub)
    return app
  }

  const noRiskHtml = await renderToString(
    makeReplayApp({
      data_status: 'COMPLETE',
      risk_level: null,
      city: { code: 'CHANGSHA', name: '长沙' },
      valid_date: '2024-03-27',
      threshold: { code: 'HEAVY', label: '大雨' },
      models: [],
      fused_mm: 5,
    }),
  )
  assert.doesNotMatch(noRiskHtml, /基于此回放创建预警/)

  const riskHtml = await renderToString(
    makeReplayApp(
      {
        data_status: 'COMPLETE',
        risk_level: 'YELLOW',
        city: { code: 'CHANGSHA', name: '长沙' },
        valid_date: '2024-03-27',
        threshold: { code: 'HEAVY', label: '大雨' },
        models: [],
        fused_mm: 30,
      },
      'STORM',
    ),
  )
  assert.match(riskHtml, /threshold&quot;:&quot;HEAVY&quot;/)

  // Warnings.vue stale preview refresh when form city/date/threshold changes
  const apiCalls = []
  const routeMock = vueRuntime.reactive({
    query: { city: 'CHANGSHA', date: '2024-03-27', threshold: 'HEAVY' },
  })
  const { exposed, scope, mountedHooks } = instantiateSetupScript('src/views/Warnings.vue', {
    'vue-router': { useRoute: () => routeMock, useRouter: () => ({ push: () => {} }) },
    '../auth': {
      auth: { hasRole: () => false, hasAnyRole: () => true },
    },
    '../api': {
      apiFetch: async (url) => {
        apiCalls.push(url)
        if (url.startsWith('/replay?city_code=WUHAN')) {
          return { data_status: 'COMPLETE', city: { code: 'WUHAN', name: '武汉' }, valid_date: '2024-03-27', models: [] }
        }
        if (url.startsWith('/replay')) {
          return { data_status: 'PARTIAL', city: { code: 'CHANGSHA', name: '长沙' }, valid_date: '2024-03-27', models: [] }
        }
        return []
      },
    },
    '../ui/labels': { formatDate: (v) => v, modelLabel: (v) => v },
  })
  try {
    await Promise.all(mountedHooks.map((fn) => fn()))
    assert.equal(exposed.preview.value.data_status, 'PARTIAL')
    assert.equal(exposed.canCreate.value, false)

    exposed.form.city = 'WUHAN'
    await vueRuntime.nextTick()
    // Wait for async reload
    await new Promise((r) => setTimeout(r, 10))
    assert.ok(apiCalls.some((u) => u.includes('/replay?city_code=WUHAN')))
    assert.equal(exposed.preview.value.city.code, 'WUHAN')
    assert.equal(exposed.canCreate.value, true)
  } finally {
    scope.stop()
  }
})

test('ui/labels.js includes SYSTEM role and USER resource_type', async () => {
  const { ROLE_LABELS, RESOURCE_TYPE, roleLabel } = await import('../frontend/src/ui/labels.js')
  assert.equal(roleLabel('SYSTEM'), '系统定时任务')
  assert.equal(ROLE_LABELS.SYSTEM, '系统定时任务')
  assert.equal(RESOURCE_TYPE.USER?.label, '用户')
})

test('Tasks.vue renders both overdue and escalated badges simultaneously', async () => {
  const render = compileVueTemplate('src/views/Tasks.vue')
  const stub = { template: '<div><slot /></div>' }
  const app = vueRuntime.createSSRApp({
    data() {
      return {
        loading: false,
        error: '',
        activeTab: '',
        tabs: [{ value: '', label: '全部' }],
        emptyTitle: '暂无任务',
        emptyDescription: '',
        rows: [
          {
            id: 1,
            public_id: 'task-overdue-escalated',
            warning_public_id: null,
            warning_title: '暴雨预警',
            assignee: 'analyst_demo',
            due_at: '2024-03-27T00:00:00Z',
            status: 'PENDING',
            overdue: true,
            escalation_level: 1,
            updated_at: '2024-03-27T00:00:00Z',
          },
        ],
        busyId: null,
        notes: {},
        switchTab: () => {},
        load: () => {},
        shortId: (v) => v,
        formatDateTime: (v) => v,
        canAct: () => false,
        act: () => {},
      }
    },
    render,
  })
  app.component('StatusBadge', stub)
  app.component('EmptyState', stub)
  app.component('TableSkeleton', stub)

  const html = await renderToString(app)
  assert.match(html, /已逾期/)
  assert.match(html, /已升级/)
})

test('App.vue navGroups filters /review and /tasks dropdown entries by role', async () => {
  const authObj = vueRuntime.reactive({
    user: { username: 'viewer_demo', roles: ['VIEWER'] },
    ready: true,
    csrf: 'c',
    clear() {
      this.user = null
      this.csrf = ''
      this.ready = true
    },
    hasRole: (r) => Boolean(authObj.user?.roles?.includes(r)),
    hasAnyRole: (...roles) => roles.some((r) => authObj.hasRole(r)),
  })
  const routeMock = vueRuntime.reactive({ path: '/', fullPath: '/', meta: {}, query: {} })
  const { exposed, scope } = instantiateSetupScript('src/App.vue', {
    'vue-router': { useRoute: () => routeMock, useRouter: () => ({ replace: () => {}, push: () => {} }) },
    './auth': { auth: authObj },
    './api': { apiFetch: async () => ({}) },
    './notifications': {
      notificationState: vueRuntime.reactive({ unread: 0 }),
      refreshUnread: async () => {},
      resetUnread: () => {},
    },
    './ui/labels': { roleLabel: (r) => r },
  })
  try {
    const warnPaths = () =>
      exposed.navGroups.value.find((g) => g.label === '预警')?.children.map((c) => c.path) || []

    assert.deepEqual(warnPaths(), ['/warnings', '/hazards', '/notifications'])

    authObj.user = { username: 'analyst_demo', roles: ['ANALYST'] }
    await vueRuntime.nextTick()
    assert.deepEqual(warnPaths(), ['/warnings', '/tasks', '/hazards', '/notifications'])

    authObj.user = { username: 'reviewer_demo', roles: ['REVIEWER'] }
    await vueRuntime.nextTick()
    assert.deepEqual(warnPaths(), ['/warnings', '/review', '/tasks', '/hazards', '/notifications'])
  } finally {
    scope.stop()
  }
})

test('WarningDetail.vue enforces ANALYST/ADMIN for submit, hides self-review, and distinguishes withdrawn closed tasks', async () => {
  const authObj = vueRuntime.reactive({
    user: { username: 'reviewer_demo', roles: ['REVIEWER'] },
    hasRole: (r) => Boolean(authObj.user?.roles?.includes(r)),
    hasAnyRole: (...roles) => roles.some((r) => authObj.hasRole(r)),
  })
  const render = compileVueTemplate('src/views/WarningDetail.vue')
  const { exposed, scope } = instantiateSetupScript('src/views/WarningDetail.vue', {
    'vue-router': { useRoute: () => ({ params: { id: 'warn-1' } }), useRouter: () => ({ push: () => {} }) },
    '../auth': { auth: authObj },
    '../api': { apiFetch: async () => ({}) },
    '../ui/labels': {
      HAZARD_TYPE: { RAINSTORM: '暴雨' },
      RISK_LEVEL: { MODERATE: { label: '中等' } },
      warningStatusLabel: (s) => s,
      hazardLabel: (h) => h,
      cityName: (c) => c,
      formatDate: (d) => d || '',
      formatDateTime: (d) => d || '',
      shortId: (v) => v || '',
    },
  })
  const stub = { template: '<div><slot /></div>' }
  const renderHtml = async () => {
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('EmptyState', stub)
    app.component('ClosedLoopStepper', stub)
    app.component('StatusBadge', stub)
    app.component('ChartPanel', stub)
    app.component('RouterLink', { template: '<a><slot /></a>' })
    return renderToString(app)
  }
  try {
    exposed.loading.value = false
    exposed.error.value = ''
    exposed.taskError.value = ''
    exposed.w.value = {
      public_id: 'warn-1',
      title: '测试预警',
      status: 'DRAFT',
      created_by: 'reviewer_demo',
      hazard_type: 'RAINSTORM',
      city_code: 'WUHAN',
      valid_date: '2024-03-27',
      fused_mm: 55,
      risk_level: 'MODERATE',
      area_text: '市区',
      impact_text: '',
      reasoning_text: '达到阈值',
      models: [],
      feedbacks: [],
    }
    exposed.tasks.value = []

    // 1) REVIEWER cannot submit own DRAFT even if isMine
    const draftHtml = await renderHtml()
    assert.doesNotMatch(draftHtml, /<button[^>]*>\s*提交审核\s*<\/button>/)

    // 2) Creator (even ADMIN) must not see self-review approve/reject controls,
    //    while another reviewer sees them
    authObj.user = { username: 'admin_demo', roles: ['ADMIN'] }
    exposed.w.value = { ...exposed.w.value, status: 'PENDING_REVIEW', created_by: 'admin_demo' }
    await vueRuntime.nextTick()
    const selfReviewHtml = await renderHtml()
    assert.doesNotMatch(selfReviewHtml, /<button[^>]*>\s*批准\s*<\/button>/)
    assert.doesNotMatch(selfReviewHtml, /<button[^>]*>\s*驳回\s*<\/button>/)

    authObj.user = { username: 'reviewer_demo', roles: ['REVIEWER'] }
    await vueRuntime.nextTick()
    const peerReviewHtml = await renderHtml()
    assert.match(peerReviewHtml, /<button[^>]*>\s*批准\s*<\/button>/)
    assert.match(peerReviewHtml, /<button[^>]*>\s*驳回\s*<\/button>/)

    // 3) Stepper notes task closed upon withdrawal as 已随撤回关闭,
    //    while normally completed task (with acked_at) stays 已完成处置
    exposed.w.value = {
      ...exposed.w.value,
      status: 'WITHDRAWN',
      withdrawn_at: '2024-03-27T01:00:00Z',
    }
    exposed.tasks.value = [
      {
        id: 9,
        status: 'COMPLETED',
        acked_at: null,
        completed_at: '2024-03-27T01:00:00Z',
        due_at: '2024-03-27T06:00:00Z',
        assignee: 'analyst_demo',
        overdue: false,
        escalation_level: 0,
      },
    ]
    await vueRuntime.nextTick()
    const responseStage = exposed.stages.value.find((s) => s.key === 'response')
    assert.equal(responseStage?.note, '已随撤回关闭')

    exposed.tasks.value = [
      {
        id: 9,
        status: 'COMPLETED',
        acked_at: '2024-03-27T00:30:00Z',
        completed_at: '2024-03-27T00:45:00Z',
        due_at: '2024-03-27T06:00:00Z',
        assignee: 'analyst_demo',
        overdue: false,
        escalation_level: 0,
      },
    ]
    await vueRuntime.nextTick()
    const ackedStage = exposed.stages.value.find((s) => s.key === 'response')
    assert.equal(ackedStage?.note, '已完成处置')
  } finally {
    scope.stop()
  }
})

test('Review.vue hides self-review approve/reject controls and marks own pending warning', async () => {
  const authObj = vueRuntime.reactive({
    user: { username: 'reviewer_demo', roles: ['REVIEWER'] },
    hasRole: (r) => Boolean(authObj.user?.roles?.includes(r)),
    hasAnyRole: (...roles) => roles.some((r) => authObj.hasRole(r)),
  })
  const render = compileVueTemplate('src/views/Review.vue')
  const { exposed, scope } = instantiateSetupScript('src/views/Review.vue', {
    '../auth': { auth: authObj },
    '../api': { apiFetch: async () => [] },
    '../ui/labels': {
      cityName: (c) => c,
      formatDate: (d) => d || '',
      formatDateTime: (d) => d || '',
      shortId: (v) => v || '',
    },
  })
  const stub = { template: '<div><slot /></div>' }
  const renderHtml = async () => {
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('StatusBadge', stub)
    app.component('EmptyState', stub)
    app.component('TableSkeleton', stub)
    app.component('RouterLink', { template: '<a><slot /></a>' })
    return renderToString(app)
  }
  try {
    exposed.loading.value = false
    exposed.activeTab.value = 'PENDING_REVIEW'
    exposed.rows.value = [
      {
        public_id: 'warn-self',
        title: '本人待审预警',
        city_code: 'WUHAN',
        valid_date: '2024-03-27',
        fused_mm: 60,
        risk_level: 'HIGH',
        created_by: 'reviewer_demo',
        status: 'PENDING_REVIEW',
      },
    ]
    const selfOnlyHtml = await renderHtml()
    assert.match(selfOnlyHtml, /不可自审/)
    assert.doesNotMatch(selfOnlyHtml, /批准/)
    assert.doesNotMatch(selfOnlyHtml, /驳回/)

    exposed.rows.value.push({
      public_id: 'warn-other',
      title: '他人待审预警',
      city_code: 'WUHAN',
      valid_date: '2024-03-27',
      fused_mm: 60,
      risk_level: 'HIGH',
      created_by: 'analyst_demo',
      status: 'PENDING_REVIEW',
    })
    const mixedHtml = await renderHtml()
    assert.match(mixedHtml, /批准/)
    assert.match(mixedHtml, /驳回/)
  } finally {
    scope.stop()
  }
})

test('api.js ERROR_ZH maps LOGIN_RATE_LIMITED, METHOD_NOT_ALLOWED, and HTTP_ERROR', async () => {
  const { registerHooks } = await import('node:module')
  registerHooks({
    resolve(specifier, context, nextResolve) {
      if ((specifier.startsWith('./') || specifier.startsWith('../')) && !specifier.endsWith('.js') && context.parentURL?.includes('/frontend/src/')) {
        return nextResolve(`${specifier}.js`, context)
      }
      return nextResolve(specifier, context)
    },
  })
  const prevFetch = globalThis.fetch
  const prevDoc = globalThis.document
  globalThis.document = { cookie: '' }
  try {
    const { apiFetch } = await import('../frontend/src/api.js')
    const cases = [
      { status: 429, code: 'LOGIN_RATE_LIMITED', expected: '尝试过于频繁，请稍后再试' },
      { status: 405, code: 'METHOD_NOT_ALLOWED', expected: '请求方法不被允许' },
      { status: 502, code: 'HTTP_ERROR', expected: '请求失败' },
    ]
    for (const c of cases) {
      globalThis.fetch = async () =>
        new Response(JSON.stringify({ error: { code: c.code, message: '' } }), {
          status: c.status,
          headers: { 'content-type': 'application/json' },
        })
      await assert.rejects(
        () => apiFetch(`/test-${c.code.toLowerCase()}`, { method: 'POST' }),
        (err) => err?.message === c.expected && err?.code === c.code,
      )
    }
  } finally {
    globalThis.fetch = prevFetch
    globalThis.document = prevDoc
  }
})

test('Monitor.vue renders badge--danger for FAILED dataset quality_status', async () => {
  const render = compileVueTemplate('src/views/Monitor.vue')
  const { exposed, scope } = instantiateSetupScript('src/views/Monitor.vue', {
    '../api': { apiFetch: async () => ({}) },
    '../ui/useCountUp': { useCountUp: (v) => v },
    '../ui/labels': {
      datasetTypeLabel: (v) => v,
      formatDate: (v) => v || '',
      formatDateTime: (v) => v || '',
      modelLabel: (v) => v,
      sourceTypeLabel: (v) => v,
    },
    '../charts/options': { coverageBar: () => ({}) },
  })
  try {
    exposed.loading.value = false
    exposed.error.value = ''
    exposed.status.value = {
      generated_at: '2024-03-27T00:00:00Z',
      records: {
        forecast: 10,
        observation: 10,
        latest_observed_date: '2024-03-27',
        latest_forecast_valid_at: '2024-03-27T00:00:00Z',
      },
      sources: [],
      datasets: [
        {
          id: 1,
          dataset_type: 'FORECAST',
          source_type: 'DEMO_SAMPLE',
          version: 'v-bad',
          quality_status: 'FAILED',
          row_count: 0,
          ingested_at: '2024-03-27T00:00:00Z',
        },
      ],
      coverage: {
        models: [],
        expected_models: ['ECMWF'],
        cities: [],
        per_city: [],
        partial_days: 0,
        dataset_version: 'v-bad',
        completeness: 'PARTIAL',
      },
    }
    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('StatusBadge', stub)
    app.component('EmptyState', stub)
    app.component('ChartPanel', stub)
    app.component('TableSkeleton', stub)
    app.component('RouterLink', { template: '<a><slot /></a>' })
    const html = await renderToString(app)
    assert.match(html, /class="badge badge--sm badge--danger"[^>]*>\s*FAILED\s*</)
  } finally {
    scope.stop()
  }
})

test('Users.vue reuses shared roleLabel so VIEWER displays 查看用户', async () => {
  const labels = await import('../frontend/src/ui/labels.js')
  const render = compileVueTemplate('src/views/Users.vue')
  const { exposed, scope } = instantiateSetupScript('src/views/Users.vue', {
    '../auth': { auth: { user: { username: 'admin_demo', roles: ['ADMIN'] } } },
    '../api': { apiFetch: async () => ({ items: [], total: 0 }) },
    '../ui/labels': labels,
  })
  try {
    assert.equal(exposed.roleName('VIEWER'), '查看用户')
    exposed.loading.value = false
    exposed.users.value = [
      { id: 1, username: 'viewer_demo', display_name: '查看演示', roles: ['VIEWER'], is_active: true },
    ]
    exposed.total.value = 1
    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('EmptyState', stub)
    app.component('TableSkeleton', stub)
    app.component('PaginationBar', stub)
    const html = await renderToString(app)
    assert.match(html, /查看用户/)
    assert.doesNotMatch(html, /查看员/)
  } finally {
    scope.stop()
  }
})


test('metrics presents dated archive provenance and actual false-alarm/miss counts', async () => {
  const render = compileVueTemplate('src/views/Metrics.vue')
  const pooled = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/results/pooled.json'), 'utf8'))
  for (const exp of pooled) {
    const bundle = key => ({ ...exp.pooled[key], ...exp.pooled[key].confusion })
    const detail = { ...exp, version: 'test', n: exp.pooled.n, threshold_mm: exp.threshold_mm_24h,
      bootstrap_interval: [0, 1], baseline: bundle('baseline'), fusion: bundle('fusion') }
    const app = vueRuntime.createSSRApp({ render, data: () => ({ detail, experiments: [], error: '', loading: false, loadDetail() {}, radarOption: null, version: 'test', ablation: null, currentAblation: null, ablationError: '', selectedAblationThreshold: 10 }) })
    app.component('ChartPanel', { template: '<div />' })
    const html = await renderToString(app)
    for (const label of ['2024-02-01', '2026-09-30', '未记录', 'Open-Meteo', '误报次数', '漏报次数']) assert.ok(html.includes(label), label)
    for (const k of ['fp', 'fn']) for (const b of ['baseline', 'fusion']) assert.ok(html.includes(`>${detail[b][k]}</td>`))
    if (detail.threshold_mm === 25) assert.ok(html.includes('召回率下降'))
  }
})


test('trial fixtures and file controls keep external samples separate and drop stale responses', async () => {
  const dir = path.join(FRONTEND, 'public/trial')
  const fixture = name => JSON.parse(fs.readFileSync(path.join(dir, name + '.json'), 'utf8'))
  const data = fixture('nanjing'), source = fixture('nanjing-source')
  assert.equal(data.rows.length, 7)
  for (const [i, row] of data.rows.entries()) {
    assert.equal(row.city, '南京'); assert.equal(row.valid_date, `2026-10-0${i + 1}`)
    assert.equal(row.reference_type, 'ERA5_PROXY'); assert.equal(Object.keys(row.models).length, 4)
  }
  assert.equal(source.hours_per_day, 24); assert.equal(source.queries.length, 2); assert.ok(source.retrieved_at_utc)
  assert.equal(fixture('missing-model').rows[0].models.gem_global, undefined)
  assert.equal(fixture('template').rows.length, 1)
  const payload = new TextEncoder().encode(JSON.stringify(data)).buffer
  let complete
  const { exposed: s, scope } = instantiateSetupScript('src/components/ReplayTrial.vue', { '../api': { apiFetch(url, options) {
    assert.equal(url, '/replay/trial?threshold_code=HEAVY'); assert.equal(options.method, 'POST'); assert.equal(options.body, payload)
    return new Promise(r => { complete = r })
  } } })
  try {
    s.selectFile({ size: 300000 }); assert.ok(s.error.value); assert.equal(s.file.value, null)
    s.selectFile({ size: payload.byteLength, arrayBuffer: async () => payload })
    const pending = s.run(); await Promise.resolve(); assert.ok(s.busy.value)
    s.selectFile(null); complete({ rows: data.rows }); await pending
    assert.equal(s.result.value, null); assert.equal(s.busy.value, false)
  } finally { scope.stop() }
})

test('ui/appearance.js is SSR-safe and cycles auto -> light -> dark', async () => {
  const { appearance, appearanceModeLabel, cycleAppearanceMode, initAppearance, setAppearanceMode } =
    await import('../frontend/src/ui/appearance.js')
  initAppearance()
  assert.equal(appearance.mode, 'auto')
  assert.equal(appearanceModeLabel('auto'), '自动')
  assert.equal(cycleAppearanceMode(), 'light')
  assert.equal(appearance.isDark, false)
  assert.equal(appearanceModeLabel('light'), '浅色')
  assert.equal(cycleAppearanceMode(), 'dark')
  assert.equal(appearance.isDark, true)
  assert.equal(appearanceModeLabel('dark'), '深色')
  assert.equal(cycleAppearanceMode(), 'auto')
  setAppearanceMode('auto')
})

test('charts/theme.js produces distinct Light and Dark Apple HIG palettes', async () => {
  const { getChartTheme, getSignalColors, getStatusColors } = await import('../frontend/src/charts/theme.js')
  const light = getChartTheme(false, false)
  const dark = getChartTheme(true, false)
  assert.equal(light.isDark, false)
  assert.equal(dark.isDark, true)
  assert.notEqual(light.text, dark.text)
  assert.notEqual(light.mapArea, dark.mapArea)
  assert.equal(getSignalColors(light).BLUE, light.blue)
  assert.equal(getStatusColors(dark).PUBLISHED, dark.green)
})

test('Metrics.vue renders multi-algorithm ablation comparison, negative results, and threshold switching', async () => {
  const render = compileVueTemplate('src/views/Metrics.vue')
  const ablationData = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/results/ablation_summary.json'), 'utf8'))
  const modelAblationData = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/results/model_ablation_summary.json'), 'utf8'))
  const latestData = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/results/latest_predictions.json'), 'utf8'))
  const { exposed, scope, mountedHooks } = instantiateSetupScript('src/views/Metrics.vue', {
    '../api': {
      apiFetch: async (url) => {
        if (url === '/metrics/experiments') return [{ version: '10mm', threshold_mm: 10, test_years: ['2026'], n: 2403, positives: 406, delta_f1: 4.38 }]
        if (url === '/metrics/experiments/10mm') {
          return {
            version: '10mm',
            threshold_mm: 10,
            test_years: ['2026'],
            sites: ['武汉'],
            n: 2403,
            positives: 406,
            baseline: { precision: 0.7105, recall: 0.7857, fpr: 0.0651, f1: 0.7462, auc: 0.9586, tp: 319, fp: 130, fn: 87, tn: 1867 },
            fusion: { precision: 0.762, recall: 0.8202, fpr: 0.0521, f1: 0.79, auc: 0.972, tp: 333, fp: 104, fn: 73, tn: 1893 },
            delta_f1: 4.38,
            bootstrap_interval: [1.57, 7.29],
            p_improve: 0.998,
            label_note: 'ERA5 proxy',
          }
        }
        if (url === '/metrics/ablation') return ablationData
        if (url === '/metrics/model-ablation') return modelAblationData
        if (url === '/metrics/latest-predictions') return latestData
        return {}
      },
    },
    '../charts/options': { baselineRadar: () => ({}), leaveOneOutBar: () => ({}) },
  })
  try {
    await Promise.all(mountedHooks.map((fn) => fn()))
    assert.equal(exposed.currentAblation.value.methods.length, 9)
    assert.equal(exposed.currentModelAblation.value.leave_one_out.length, 4)
    assert.equal(exposed.pairSubsets.value.length, 6)
    assert.ok(exposed.currentLatest.value.methods.length >= 3)

    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('ChartPanel', stub)
    const html10 = await renderToString(app)
    assert.match(html10, /多算法消融对比/)
    assert.match(html10, /已验证负结果对照/)
    assert.match(html10, /Logistic Stacking/)
    assert.match(html10, /0\.7900/)
    assert.match(html10, /负结果 3/)
    assert.match(html10, /模式级消融/)
    assert.match(html10, /留一法/)
    assert.match(html10, /最新数据预测/)
    assert.match(html10, /最新预报日/)

    exposed.selectedAblationThreshold.value = 25
    await vueRuntime.nextTick()
    assert.equal(exposed.currentAblation.value.threshold_mm_24h, 25)
    assert.equal(exposed.currentAblation.value.test_positives, 124)

    exposed.selectedAblationThreshold.value = 50
    await vueRuntime.nextTick()
    const html50 = await renderToString(app)
    assert.match(html50, /50mm\/24h 为暴雨级探索阈值/)
  } finally {
    scope.stop()
  }
})

test('ui/labels.js aligns 8 teacher-mandated hazards, RED level, and new audit labels', async () => {
  const { HAZARD_TYPE, RISK_LEVEL, AUDIT_ACTION, RESOURCE_TYPE } = await import('../frontend/src/ui/labels.js')
  assert.deepEqual(
    Object.keys(HAZARD_TYPE).sort(),
    ['COLD_WAVE', 'DROUGHT', 'HAIL_WIND', 'HEATWAVE', 'RAINSTORM', 'SNOWSTORM', 'THUNDERSTORM', 'TYPHOON'],
  )
  assert.equal(HAZARD_TYPE.SNOWSTORM, '雪灾')
  assert.equal(HAZARD_TYPE.COLD_WAVE, '低温')
  assert.equal(HAZARD_TYPE.HAIL_WIND, '风雹')
  assert.equal(RISK_LEVEL.RED?.label, '红色（极高）')
  assert.equal(AUDIT_ACTION.HAZARD_TRIAL?.label, '重点灾种试算')
  assert.equal(AUDIT_ACTION.HAZARD_ASSESSMENT_CREATE?.label, '保存灾种研判')
  assert.equal(AUDIT_ACTION.HAZARD_PREDICT?.label, '基本灾种预测')
  assert.equal(AUDIT_ACTION.LIVE_FORECAST_RUN?.label, '执行实时预测')
  assert.equal(AUDIT_ACTION.LIVE_FORECAST_VERIFY?.label, '实况动态回验')
  assert.equal(RESOURCE_TYPE.hazard?.label, '灾种')
  assert.equal(RESOURCE_TYPE.hazard_assessment?.label, '灾种研判')
  assert.equal(RESOURCE_TYPE.prediction_run?.label, '预测批次')
})

test('Hazards.vue renders 4 key + 4 basic workbench without legacy framework copy and enforces VIEWER readonly', async () => {
  const render = compileVueTemplate('src/views/Hazards.vue')
  const sampleHazards = {
    summary: { total: 8, implemented: 4, key: 4, basic: 4 },
    hazards: [
      {
        code: 'RAINSTORM',
        name: '暴雨',
        tier: 'KEY',
        status: 'IMPLEMENTED',
        indicator: '24 小时累计降水',
        unit: 'mm',
        thresholds: [{ code: 'HEAVY', label: '大雨', value: 25, level: 'YELLOW' }],
        data_sources: ['Open-Meteo'],
        judgement: '四模式融合',
        note: '重点',
      },
      {
        code: 'TYPHOON',
        name: '台风',
        tier: 'KEY',
        status: 'IMPLEMENTED',
        indicator: '10 米最大风速',
        unit: 'm/s',
        thresholds: [{ code: 'YELLOW', label: '强热带风暴', value: 24.5, level: 'YELLOW' }],
        data_sources: ['ERA5'],
        judgement: '风速分级',
        note: '重点',
      },
      {
        code: 'HEATWAVE',
        name: '高温',
        tier: 'BASIC',
        status: 'BASIC',
        indicator: '日最高气温',
        unit: '°C',
        thresholds: [{ code: 'YELLOW', label: '高温', value: 35, level: 'YELLOW' }],
        data_sources: ['观测'],
        judgement: '温度分级',
        note: '基本',
      },
    ],
  }
  const authObj = vueRuntime.reactive({
    user: { username: 'viewer_demo', roles: ['VIEWER'] },
    hasRole: (r) => authObj.user.roles.includes(r),
    hasAnyRole: (...roles) => roles.some((r) => authObj.user.roles.includes(r)),
  })
  const { exposed, scope, mountedHooks } = instantiateSetupScript('src/views/Hazards.vue', {
    'vue-router': { useRoute: () => ({ query: {} }), useRouter: () => ({ push: () => {} }) },
    '../auth': { auth: authObj },
    '../api': {
      apiFetch: async (url) => {
        if (url === '/hazards') return sampleHazards
        if (url.endsWith('/cases')) {
          return {
            hazard_type: 'TYPHOON',
            cases: [
              {
                case_id: 'TYPHOON-HAIKOU',
                city_name: '海口',
                valid_date: '2024-09-06',
                indicator_value: 29.73,
                indicator_unit: 'm/s',
                risk_level: 'YELLOW',
                suggested_threshold_code: 'YELLOW',
                event_note: '摩羯台风',
                auxiliary: { gust_max_ms: 42.5 },
              },
            ],
          }
        }
        if (url.endsWith('/presets')) {
          return {
            hazard_type: 'HEATWAVE',
            hazard_name: '高温',
            indicator_name: '日最高气温',
            indicator_unit: '°C',
            fields: [{ name: 'max_temp_c', label: '日最高气温', unit: '°C', required: true, min: -50, max: 60, step: 0.1, hint: '高温≥35' }],
            presets: [{ key: 'BOUNDARY', label: '临界触发', summary: '35.0°C', inputs: { max_temp_c: 35.0 } }],
          }
        }
        return {}
      },
    },
  })
  try {
    await Promise.all(mountedHooks.map((fn) => fn()))
    const stub = { template: '<div><slot /></div>' }
    const renderHtml = () => {
      const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
      app.component('StatusBadge', stub)
      app.component('EmptyState', stub)
      app.component('TableSkeleton', stub)
      return renderToString(app)
    }

    const viewerKeyHtml = await renderHtml()
    assert.match(viewerKeyHtml, /4 类重点闭环 · 4 类基本预测/)
    assert.match(viewerKeyHtml, /海口/)
    assert.doesNotMatch(viewerKeyHtml, /扩展框架/)
    assert.doesNotMatch(viewerKeyHtml, /保存研判并建预警/)

    authObj.user = { username: 'analyst_demo', roles: ['ANALYST'] }
    await vueRuntime.nextTick()
    const analystKeyHtml = await renderHtml()
    assert.match(analystKeyHtml, /保存研判并建预警/)
    assert.match(analystKeyHtml, /运行试算/)

    exposed.activeSection.value = 'basic'
    await vueRuntime.nextTick()
    const analystBasicHtml = await renderHtml()
    assert.match(analystBasicHtml, /运行在线预测/)
    assert.match(analystBasicHtml, /临界触发/)
  } finally {
    scope.stop()
  }
})

test('Warnings.vue filters by hazard_type, renders dynamic units, and supports assessment_id draft creation', async () => {
  const render = compileVueTemplate('src/views/Warnings.vue')
  const apiCalls = []
  const routeMock = vueRuntime.reactive({
    query: { hazard_type: 'TYPHOON', assessment_id: '7' },
  })
  const authObj = vueRuntime.reactive({
    user: { username: 'analyst_demo', roles: ['ANALYST'] },
    hasRole: (r) => authObj.user.roles.includes(r),
    hasAnyRole: (...roles) => roles.some((r) => authObj.user.roles.includes(r)),
  })
  const { exposed, scope, mountedHooks } = instantiateSetupScript('src/views/Warnings.vue', {
    'vue-router': { useRoute: () => routeMock, useRouter: () => ({ push: () => {}, replace: () => {} }) },
    '../auth': { auth: authObj },
    '../api': {
      apiFetch: async (url) => {
        apiCalls.push(url)
        if (url === '/hazards/assessments/7') {
          return {
            id: 7,
            hazard_type: 'TYPHOON',
            city_code: 'EXT_HAIKOU',
            city_name: '海口',
            valid_date: '2024-09-06',
            indicator_name: '10 米最大风速',
            indicator_unit: 'm/s',
            indicator_value: 29.73,
            risk_level: 'YELLOW',
            threshold_code: 'YELLOW',
            source_mode: 'ERA5_ARCHIVE',
          }
        }
        if (url.startsWith('/warnings')) {
          return [
            {
              public_id: 'warn-typhoon-1',
              hazard_type: 'TYPHOON',
              city_code: 'EXT_HAIKOU',
              city_name: '海口',
              valid_date: '2024-09-06',
              indicator_value: 29.73,
              indicator_unit: 'm/s',
              fused_mm: 29.73,
              risk_level: 'YELLOW',
              status: 'PUBLISHED',
              title: '海口台风预警',
            },
          ]
        }
        return []
      },
    },
    '../ui/labels': { HAZARD_TYPE: { RAINSTORM: '暴雨', TYPHOON: '台风' }, formatDate: (v) => v, modelLabel: (v) => v },
  })
  try {
    await Promise.all(mountedHooks.map((fn) => fn()))
    assert.equal(exposed.canCreate.value, true)
    assert.equal(exposed.assessmentPreview.value.indicator_unit, 'm/s')

    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('StatusBadge', stub)
    app.component('EmptyState', stub)
    app.component('TableSkeleton', stub)
    const html = await renderToString(app)
    assert.match(html, /重点灾种研判依据/)
    assert.match(html, /29\.73 m\/s/)
    assert.match(html, /海口台风预警/)

    await exposed.switchHazard('SNOWSTORM')
    assert.ok(apiCalls.some((u) => u === '/warnings?hazard_type=SNOWSTORM'))
  } finally {
    scope.stop()
  }
})

test('WarningDetail.vue renders non-rainstorm assessment provenance and dynamic units', async () => {
  const render = compileVueTemplate('src/views/WarningDetail.vue')
  const { exposed, scope } = instantiateSetupScript('src/views/WarningDetail.vue', {
    'vue-router': { useRoute: () => ({ params: { publicId: 'warn-typhoon' } }), useRouter: () => ({ push: () => {} }) },
    '../auth': { auth: { user: { username: 'viewer_demo', roles: ['VIEWER'] }, hasRole: () => false, hasAnyRole: () => false } },
    '../api': { apiFetch: async () => ({}) },
    '../ui/labels': {
      HAZARD_TYPE: { TYPHOON: '台风' },
      formatDate: (v) => v || '',
      formatDateTime: (v) => v || '',
      shortId: (v) => v || '',
    },
    '../charts/options': { modelBar: () => ({}) },
  })
  try {
    exposed.loading.value = false
    exposed.w.value = {
      public_id: 'warn-typhoon',
      hazard_type: 'TYPHOON',
      status: 'PUBLISHED',
      title: '海口台风黄色预警',
      area_text: '海口市沿海',
      impact_text: '阵风较大',
      reasoning_text: '达到强热带风暴阈值',
      city_code: 'EXT_HAIKOU',
      city_name: '海口',
      valid_date: '2024-09-06',
      indicator_name: '10 米最大风速',
      indicator_unit: 'm/s',
      indicator_value: 29.73,
      fused_mm: 29.73,
      risk_level: 'YELLOW',
      created_by: 'analyst_demo',
      models: [],
      assessment: {
        id: 12,
        hazard_type: 'TYPHOON',
        city_code: 'EXT_HAIKOU',
        city_name: '海口',
        valid_date: '2024-09-06',
        indicator_name: '10 米最大风速',
        indicator_unit: 'm/s',
        indicator_value: 29.73,
        risk_level: 'YELLOW',
        threshold_code: 'YELLOW',
        source_mode: 'ERA5_ARCHIVE',
        payload_json: {
          event_note: '摩羯台风过境',
          auxiliary: { gust_max_ms: 42.5 },
          provenance: { provider: 'Open-Meteo ERA5 Archive', sha256_response: 'abcdef1234567890' },
        },
        created_at: '2026-12-09T01:00:00Z',
      },
    }
    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('StatusBadge', stub)
    app.component('EmptyState', stub)
    app.component('ClosedLoopStepper', stub)
    app.component('ChartPanel', stub)
    const html = await renderToString(app)
    assert.match(html, /重点灾种研判追溯/)
    assert.match(html, /29\.73 m\/s/)
    assert.match(html, /Open-Meteo ERA5 Archive/)
    assert.match(html, /gust_max_ms=42\.5/)
    assert.doesNotMatch(html, /四模式降水/)
  } finally {
    scope.stop()
  }
})

test('cityCoords pins NANJING first, router exposes /live, and LiveForecast.vue renders Nanjing & 8 hazards', async () => {
  const { CITY_COORDS } = await import(pathToFileURL(path.join(FRONTEND, 'src/data/cityCoords.js')).href)
  assert.equal(Object.keys(CITY_COORDS)[0], 'NANJING')
  assert.deepEqual(CITY_COORDS.NANJING, [118.7969, 32.0603])
  assert.equal(Object.keys(CITY_COORDS).length, 10)

  const routerSrc = fs.readFileSync(path.join(FRONTEND, 'src/router.js'), 'utf8')
  assert.match(routerSrc, /path:\s*'\/live'/)

  const render = compileVueTemplate('src/views/LiveForecast.vue')
  const authObj = vueRuntime.reactive({
    user: { username: 'analyst_demo', roles: ['ANALYST'] },
    hasRole: (r) => authObj.user.roles.includes(r),
    hasAnyRole: (...roles) => roles.some((r) => authObj.user.roles.includes(r)),
  })
  const sampleLive = {
    city_code: 'NANJING',
    city_name: '南京',
    lat: 32.0603,
    lon: 118.7969,
    is_featured: true,
    data_source: 'OPEN_METEO_LIVE',
    cache_hit: false,
    fetched_at: '2026-12-22T22:00:00+08:00',
    fallback_reason: null,
    comparison_summary: { n_days: 2, fusion_mae_mm: 0.4, baseline_mae_mm: 1.2, hit_rate_10mm: 1.0 },
    past_comparison: [
      { date: '2026-12-20', fused_mean_mm: 1.0, fused_skill_mm: 1.0, observed_mm: 0.6, abs_error_mm: 0.4, hit_10mm: true },
    ],
    future_days: [
      {
        date: '2026-12-22',
        models: { ecmwf_ifs025: 12.0, gfs_global: 10.0, icon_global: 14.0, gem_global: 8.0 },
        fused_mean_mm: 11.0,
        fused_skill_mm: 11.1,
        risk_level: 'BLUE',
      },
    ],
    hazards_summary: [
      { code: 'RAINSTORM', name: '暴雨', tier: 'KEY', indicator: '24 小时累计降水', unit: 'mm', peak_value: 11.0, peak_date: '2026-12-22', risk_level: 'BLUE', threshold_code: 'MODERATE', threshold_label: '中雨', can_create_warning: true },
      { code: 'TYPHOON', name: '台风', tier: 'KEY', indicator: '10 米最大风速', unit: 'm/s', peak_value: 6.2, peak_date: '2026-12-22', risk_level: null, threshold_code: null, threshold_label: null, can_create_warning: false },
      { code: 'SNOWSTORM', name: '雪灾', tier: 'KEY', indicator: '24 小时累计降雪量', unit: 'cm', peak_value: 0, peak_date: '2026-12-22', risk_level: null, threshold_code: null, threshold_label: null, can_create_warning: false },
      { code: 'THUNDERSTORM', name: '雷电', tier: 'KEY', indicator: 'CAPE', unit: 'J/kg', peak_value: 120, peak_date: '2026-12-22', risk_level: null, threshold_code: null, threshold_label: null, can_create_warning: false },
      { code: 'DROUGHT', name: '干旱', tier: 'BASIC', indicator: '连续无有效降水日数', unit: '天', peak_value: 2, peak_date: '2026-12-22', risk_level: null, threshold_code: null, threshold_label: null, can_create_warning: false },
      { code: 'HEATWAVE', name: '高温', tier: 'BASIC', indicator: '日最高气温', unit: '°C', peak_value: 10, peak_date: '2026-12-22', risk_level: null, threshold_code: null, threshold_label: null, can_create_warning: false },
      { code: 'COLD_WAVE', name: '低温', tier: 'BASIC', indicator: '48 小时降温幅度', unit: '°C', peak_value: 3, peak_date: '2026-12-22', risk_level: null, threshold_code: null, threshold_label: null, can_create_warning: false },
      { code: 'HAIL_WIND', name: '风雹', tier: 'BASIC', indicator: '短时最大阵风', unit: 'm/s', peak_value: 8.5, peak_date: '2026-12-22', risk_level: null, threshold_code: null, threshold_label: null, can_create_warning: false },
    ],
  }
  const sampleRun = {
    public_id: 'PR-ABCDEF123456',
    city_code: 'GEO_2037013',
    city_name: '哈尔滨',
    lat: 45.8038,
    lon: 126.5349,
    forecast_days: 3,
    fusion_strategy: 'skill_weighted',
    weights: { ecmwf_ifs025: 0.263, gfs_global: 0.2347, icon_global: 0.259, gem_global: 0.2433 },
    data_source: 'OPEN_METEO_LIVE',
    status: 'PREDICTED',
    fetch_latency_ms: 215,
    payload_sha256: 'c'.repeat(64),
    provenance: {
      endpoint: 'https://api.open-meteo.com/v1/forecast',
      request_url: 'https://api.open-meteo.com/v1/forecast?latitude=45.8038&longitude=126.5349',
      fetch_latency_ms: 215,
      payload_sha256: 'c'.repeat(64),
      hourly_points: 120,
    },
    verification: null,
    created_at: '2026-12-22T14:00:00',
    result: {
      ...sampleLive,
      city_code: 'GEO_2037013',
      city_name: '哈尔滨',
      lat: 45.8038,
      lon: 126.5349,
      fusion_strategy: 'skill_weighted',
      provenance: { fetch_latency_ms: 215, payload_sha256: 'c'.repeat(64), hourly_points: 120 },
    },
  }
  const { exposed, scope, mountedHooks } = instantiateSetupScript('src/views/LiveForecast.vue', {
    'vue-router': { useRouter: () => ({ push: () => {} }) },
    '../auth': { auth: authObj },
    '../ui/labels': { formatDateTime: (v) => v || '' },
    '../api': {
      apiFetch: async (url, options = {}) => {
        if (url === '/cities') return [{ code: 'NANJING', name: '南京' }]
        if (url.startsWith('/forecast/geocode')) {
          return {
            items: [{ city_code: 'GEO_2037013', city_name: '哈尔滨', admin1: '黑龙江省', country: '中国', lat: 45.8038, lon: 126.5349, source: 'OPEN_METEO_GEOCODING' }],
          }
        }
        if (url === '/forecast/live/run' && options.method === 'POST') return sampleRun
        if (url === `/forecast/runs/${sampleRun.public_id}/verify` && options.method === 'POST') {
          return {
            ...sampleRun,
            status: 'VERIFIED',
            verification: {
              n_days: 2,
              fusion_mae_mm: 0.35,
              baseline_mae_mm: 1.1,
              hit_rate_10mm: 1.0,
              verify_source: 'OPEN_METEO_LIVE',
              verify_latency_ms: 98,
              verify_sha256: 'd'.repeat(64),
              verified_at: '2026-12-22T22:30:00+08:00',
              days: [{ date: '2026-12-21', predicted_mm: 1.0, ecmwf_mm: 1.8, observed_mm: 0.65, abs_error_mm: 0.35, hit_10mm: true }],
            },
          }
        }
        if (url.startsWith('/forecast/runs')) {
          return { items: [{ ...sampleRun, result: undefined }] }
        }
        if (url.startsWith('/forecast/live/overview')) {
          return {
            cities: [{ city_code: 'NANJING', city_name: '南京', is_featured: true, next_24h_date: '2026-12-22', fused_mean_mm: 11.0, fused_skill_mm: 11.1, past_mae_mm: 0.4, highest_risk_level: 'BLUE', highest_hazard_name: '暴雨' }],
          }
        }
        if (url.startsWith('/forecast/live')) return sampleLive
        return {}
      },
    },
    '../charts/options': { buildLivePrecipOption: () => ({}), buildLiveHazardOption: () => ({}) },
  })
  try {
    await Promise.all(mountedHooks.map((fn) => fn()))
    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('ChartPanel', stub)
    app.component('ClosedLoopStepper', stub)
    app.component('EmptyState', stub)
    app.component('StatusBadge', stub)
    app.component('TableSkeleton', stub)
    const html = await renderToString(app)
    assert.match(html, /实时预报中心/)
    assert.match(html, /动态实时预测控制台/)
    assert.match(html, /检索任意城市/)
    assert.match(html, /立即执行实时预测/)
    assert.match(html, /融合策略/)
    assert.match(html, /实时预测闭环台账/)
    assert.match(html, /PR-ABCDEF123456/)
    assert.match(html, /重点属地/)
    assert.match(html, /一键生成研判并创建预警/)
    assert.match(html, /全 8 灾种未来 1 天实时风险研判/)
    assert.match(html, /2024 技能权重仅作用于暴雨降水/)
    assert.match(html, /方法：四模式等权融合/)
    assert.match(html, /方法：四模式包络最大值（防灾保守）/)
    assert.match(html, /方法：四模式等权均值/)
    assert.match(html, /方法：四模式最低温均值 · 48h 降幅/)
    assert.match(html, /方法：融合降水 &lt;1mm 连续干日/)
    assert.match(html, /十城未来 24h 实时态势总表/)
    assert.match(html, /台风·风雹/)
    assert.match(html, /雷电·CAPE/)

    let scrolledOpts = null
    exposed.metricSectionRef.value = {
      scrollIntoView(opts) {
        scrolledOpts = opts
      },
    }
    exposed.focusHazardCurve('TYPHOON')
    assert.equal(exposed.activeMetricTab.value, 'wind')
    assert.deepEqual(scrolledOpts, { behavior: 'smooth', block: 'start' })

    exposed.geocodeQuery.value = '哈尔滨'
    await exposed.searchGeocode()
    assert.equal(exposed.geocodeResults.value.length, 1)
    exposed.applyGeocodeCandidate(exposed.geocodeResults.value[0])
    await exposed.runDynamicPrediction()
    assert.equal(exposed.activeRun.value?.public_id, 'PR-ABCDEF123456')
    await exposed.verifyRun('PR-ABCDEF123456')
    assert.equal(exposed.activeRun.value?.status, 'VERIFIED')
    const verifiedHtml = await renderToString(app)
    assert.match(verifiedHtml, /215 ms/)
    assert.match(verifiedHtml, /已实况回验/)
    assert.match(verifiedHtml, /0\.35 mm/)

    exposed.drillMode.value = true
    await vueRuntime.nextTick()
    const drillHtml = await renderToString(app)
    assert.match(drillHtml, /教学闭环演练：已开启/)
    assert.match(drillHtml, /一键生成演练预警/)

    // Manual coordinate/name edit clears stale cityCode
    exposed.form.cityCode = 'NANJING'
    exposed.onManualLocationInput()
    assert.equal(exposed.form.cityCode, '')

    // Refreshing a non-builtin geocoded city re-runs POST /forecast/live/run instead of 400 GET
    exposed.selectedCity.value = 'GEO_2037013'
    exposed.form.cityCode = 'GEO_2037013'
    exposed.form.cityName = '哈尔滨'
    exposed.form.lat = 45.8038
    exposed.form.lon = 126.5349
    exposed.activeRun.value = null
    await exposed.refreshAll()
    assert.equal(exposed.activeRun.value?.public_id, 'PR-ABCDEF123456')
  } finally {
    scope.stop()
  }
})

test('Replay.vue guards NANJING selection with guidance link instead of 404 request', async () => {
  const render = compileVueTemplate('src/views/Replay.vue')
  let replayCalls = 0
  const authObj = vueRuntime.reactive({
    user: { username: 'analyst_demo', roles: ['ANALYST'] },
    hasRole: (r) => authObj.user.roles.includes(r),
    hasAnyRole: (...roles) => roles.some((r) => authObj.user.roles.includes(r)),
  })
  const { exposed, scope, mountedHooks } = instantiateSetupScript('src/views/Replay.vue', {
    '../auth': { auth: authObj },
    '../api': {
      apiFetch: async (url) => {
        if (url === '/cities') return [{ code: 'NANJING', name: '南京' }, { code: 'CHANGSHA', name: '长沙' }]
        if (url.startsWith('/replay')) replayCalls += 1
        return {}
      },
    },
    '../charts/options': { modelBar: () => ({}), modelRadar: () => ({}) },
  })
  try {
    await Promise.all(mountedHooks.map((fn) => fn()))
    exposed.city.value = 'NANJING'
    await exposed.load()
    assert.equal(replayCalls, 0)
    assert.equal(exposed.error.value, '')
    const stub = { template: '<div><slot /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('StatusBadge', stub)
    app.component('ClosedLoopStepper', stub)
    app.component('ChartPanel', stub)
    app.component('ReplayTrial', stub)
    const html = await renderToString(app)
    assert.match(html, /前往南京实时预报中心/)
  } finally {
    scope.stop()
  }
})

test('chinaMap and worldLandMap configure roam/scaleLimit and Dashboard.vue supports scope toggle + DB cities', async () => {
  const { chinaMap, worldLandMap } = await import(pathToFileURL(path.join(FRONTEND, 'src/charts/options.js')).href)
  const opt = chinaMap([
    { name: '南京', lon: 118.7969, lat: 32.0603, count: 1, risk: 'BLUE' },
    { name: '哈尔滨', lon: 126.65, lat: 45.75, count: 0, liveRunCount: 2, risk: null },
  ])
  assert.equal(opt.geo.roam, true)
  assert.deepEqual(opt.geo.scaleLimit, { min: 0.9, max: 6 })
  assert.equal(opt.geo.zoom, 1.32)
  assert.equal(opt.series.length, 3)
  assert.equal(opt.series[1].name, '实时预测城市')
  assert.equal(opt.series[1].data.length, 1)
  assert.equal(opt.series[1].data[0].name, '哈尔滨')

  const worldOpt = worldLandMap([
    { name: '南京', lon: 118.7969, lat: 32.0603, count: 1, liveRunCount: 2, risk: 'BLUE' },
    { name: '洛杉矶', lon: -118.2437, lat: 34.0522, count: 0, liveRunCount: 1, risk: null },
    { name: '武汉', lon: 114.3055, lat: 30.5928, count: 0, liveRunCount: 0, risk: null },
  ])
  assert.equal(worldOpt.geo.map, 'world-land')
  assert.equal(worldOpt.geo.silent, true)
  assert.equal(worldOpt.geo.roam, true)
  assert.deepEqual(worldOpt.geo.scaleLimit, { min: 0.9, max: 50 })
  assert.equal(worldOpt.series.length, 3)
  assert.equal(worldOpt.series[0].data.length, 1)
  assert.equal(worldOpt.series[1].data.length, 1)
  assert.equal(worldOpt.series[1].data[0].name, '洛杉矶')
  assert.equal(worldOpt.series[2].data.length, 1)

  const render = compileVueTemplate('src/views/Dashboard.vue')
  const { exposed, scope, mountedHooks } = instantiateSetupScript('src/views/Dashboard.vue', {
    '../api': {
      apiFetch: async (url) => {
        if (url === '/cities') return [{ code: 'NANJING', name: '南京' }, { code: 'SHANGHAI', name: '上海' }]
        if (url === '/metrics/experiments') return []
        if (url === '/metrics/experiments/10mm') {
          return {
            baseline: { f1: 0.74, fpr: 0.06, auc: 0.95 },
            fusion: { f1: 0.79, fpr: 0.05, auc: 0.97 },
            delta_f1: 4.38,
            bootstrap_interval: [1.5, 7.2],
            p_improve: 0.998,
          }
        }
        if (url === '/warnings') return []
        if (url.startsWith('/forecast/runs')) {
          return {
            items: [
              { city_code: 'NANJING', city_name: '南京', lat: 32.0603, lon: 118.7969 },
              { city_code: 'GEO_HRB', city_name: '哈尔滨', lat: 45.75, lon: 126.65 },
              { city_code: 'GEO_LA', city_name: '洛杉矶', lat: 34.0522, lon: -118.2437 },
              { city_code: 'GEO_TYO', city_name: '东京', lat: 35.6762, lon: 139.6503 },
            ],
          }
        }
        if (url.startsWith('/forecast/live')) return { future_days: [], comparison_summary: {}, hazards_summary: [] }
        return {}
      },
    },
    '../ui/useCountUp': { useCountUp: (v) => v },
    '../data/cityCoords': {
      CITY_COORDS: {
        NANJING: [118.7969, 32.0603],
        SHANGHAI: [121.4737, 31.2304],
      },
    },
    '../charts/options': {
      baselineRadar: () => ({}),
      chinaMap,
      worldLandMap,
      modelBar: () => ({}),
      statusBar: () => ({}),
    },
  })
  try {
    await Promise.all(mountedHooks.map((fn) => fn()))
    const stub = { template: '<div><slot /><slot name="overlay" /></div>' }
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...exposed }), render })
    app.component('StatusBadge', stub)
    app.component('EmptyState', stub)
    app.component('TableSkeleton', stub)
    app.component('ChartPanel', stub)
    app.component('RouterLink', { template: '<a><slot /></a>' })
    const html = await renderToString(app)
    assert.match(html, /中国/)
    assert.match(html, /全球/)
    assert.match(html, /放大地图/)
    assert.match(html, /缩小地图/)
    assert.match(html, /重置地图视角/)
    assert.match(html, /聚焦南京/)
    assert.match(html, /1\.3×/)

    assert.equal(exposed.worldMapPoints.value.length, 5)
    assert.deepEqual(
      exposed.chinaMapPoints.value.map((p) => p.name).sort(),
      ['上海', '南京', '哈尔滨'].sort(),
    )
    assert.equal(exposed.mapOption.value.geo.map, 'china')
    exposed.setMapScope('world')
    assert.equal(exposed.mapOption.value.geo.map, 'world-land')
    assert.equal(exposed.mapZoom.value, 1.15)

    // Clicking dense city (南京, near 上海) uses higher adaptive zoom than isolated city (洛杉矶)
    exposed.onMapPointClick({ name: '南京', lon: 118.7969, lat: 32.0603 })
    assert.equal(exposed.mapFocusActive.value, true)
    assert.equal(exposed.focusButtonLabel.value, '聚焦南京')
    const nanjingWorldZoom = exposed.mapZoom.value
    assert.equal(nanjingWorldZoom, 12)

    exposed.onMapPointClick({ name: '哈尔滨', lon: 126.65, lat: 45.75 })
    assert.equal(exposed.focusedCity.value.name, '哈尔滨')
    assert.equal(exposed.focusButtonLabel.value, '聚焦哈尔滨')
    assert.equal(exposed.mapFocusActive.value, true)
    assert.equal(exposed.mapZoom.value, 6)
    const harbinHtml = await renderToString(app)
    assert.match(harbinHtml, /聚焦哈尔滨/)

    // Switching to china scope while focused on a live-predicted Chinese city (哈尔滨) keeps focus label
    exposed.setMapScope('china')
    assert.equal(exposed.mapFocusActive.value, false)
    assert.equal(exposed.focusButtonLabel.value, '聚焦哈尔滨')
    exposed.setMapScope('world')

    exposed.onMapPointClick({ name: '洛杉矶', lon: -118.2437, lat: 34.0522 })
    assert.equal(exposed.focusButtonLabel.value, '聚焦洛杉矶')
    const laWorldZoom = exposed.mapZoom.value
    assert.equal(laWorldZoom, 5)
    assert.ok(nanjingWorldZoom > laWorldZoom)

    // Zooming in on world map clamps at 50x
    for (let i = 0; i < 8; i += 1) exposed.zoomInMap()
    assert.equal(exposed.mapZoom.value, 50)

    // Switching back to china scope from an overseas focused city resets to 聚焦南京
    exposed.setMapScope('china')
    assert.equal(exposed.mapFocusActive.value, false)
    assert.equal(exposed.focusButtonLabel.value, '聚焦南京')
    assert.equal(exposed.mapZoom.value, 1.32)

    exposed.focusActiveCity()
    assert.equal(exposed.mapFocusActive.value, true)
    assert.equal(exposed.mapZoom.value, 4)
    exposed.zoomInMap()
    exposed.zoomInMap()
    exposed.zoomInMap()
    assert.equal(exposed.mapZoom.value, 6)
    exposed.resetMapView()
    assert.equal(exposed.mapFocusActive.value, false)
    assert.equal(exposed.mapZoom.value, 1.32)
    exposed.zoomOutMap()
    exposed.zoomOutMap()
    assert.equal(exposed.mapZoom.value, 0.9)
  } finally {
    scope.stop()
  }
})

test('PaginationBar renders total pages, first/last buttons, and jump-to-page form', async () => {
  const render = compileVueTemplate('src/components/PaginationBar.vue')
  const emitted = []
  const props = { page: 2, pageSize: 20, total: 95, hasNext: true, loading: false }
  const { exposed, scope } = instantiateSetupScript('src/components/PaginationBar.vue', {}, {
    props,
    emit: (name, payload) => emitted.push([name, payload]),
  })
  try {
    const app = vueRuntime.createSSRApp({ setup: () => ({ ...props, ...exposed }), render })
    const html = await renderToString(app)
    assert.match(html, /第 2 \/ 5 页 · 共 95 条 · 每页 20 条/)
    assert.match(html, /首页/)
    assert.match(html, /末页/)
    assert.match(html, /跳至/)
    assert.match(html, /跳转/)

    exposed.jumpValue.value = '9'
    exposed.submitJump()
    assert.deepEqual(emitted, [['change', 5]])
  } finally {
    scope.stop()
  }
})
