<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-brand">
        <span class="login-mark" aria-hidden="true">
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
        <div>
          <h1 class="login-title">气象灾害预警系统</h1>
          <div class="login-sub">多源融合决策支持平台</div>
        </div>
      </div>

      <div class="signal-legend" aria-label="预警信号等级">
        <span class="signal-key signal-key--blue">蓝</span>
        <span class="signal-key signal-key--yellow">黄</span>
        <span class="signal-key signal-key--orange">橙</span>
        <span class="signal-key signal-key--red">红</span>
        <span class="signal-note">四级信号 · 本系统接入蓝 / 黄 / 橙</span>
      </div>

      <form @submit.prevent="submit">
        <div class="field">
          <label class="field-label" for="login-username">用户名</label>
          <input
            id="login-username"
            v-model="username"
            autocomplete="username"
            placeholder="请输入用户名"
          />
        </div>
        <div class="field">
          <label class="field-label" for="login-password">密码</label>
          <input
            id="login-password"
            v-model="password"
            type="password"
            autocomplete="current-password"
            placeholder="请输入密码"
          />
        </div>

        <Transition name="slide-fade">
          <div v-if="error" class="alert alert--error" role="alert" style="margin-bottom: 16px">
            <span class="alert-icon" aria-hidden="true">!</span>
            <div>{{ error }}</div>
          </div>
        </Transition>

        <button class="btn btn-primary btn-block" type="submit" :disabled="submitting">
          <span v-if="submitting" class="spinner"></span>
          {{ submitting ? '登录中…' : '登录' }}
        </button>
      </form>

      <p class="login-note">演示账号由本地 .env 配置，密码不写死在代码或文档中。</p>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiFetch } from '../api'
import { auth } from '../auth'

const route = useRoute()
const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const submitting = ref(false)

function safeRedirect(target) {
  if (typeof target !== 'string') return '/'
  if (!target.startsWith('/') || target.startsWith('//')) return '/'
  return target
}

async function submit() {
  error.value = ''
  submitting.value = true
  try {
    const res = await apiFetch('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username: username.value, password: password.value })
    })
    auth.set(res.user, res.csrf_token)
    router.push(safeRedirect(route.query?.redirect))
  } catch (e) {
    error.value = e.message
  } finally {
    submitting.value = false
  }
}
</script>
