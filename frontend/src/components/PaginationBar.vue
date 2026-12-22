<template>
  <div class="pagination">
    <div class="pagination-info" aria-live="polite">
      <template v-if="totalPages != null">
        第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条 · 每页 {{ pageSize }} 条
      </template>
      <template v-else>
        第 {{ page }} 页 · 每页 {{ pageSize }} 条
      </template>
    </div>
    <div class="pagination-controls">
      <button
        v-if="totalPages != null"
        class="pagination-btn"
        type="button"
        :disabled="loading || page <= 1"
        aria-label="首页"
        @click="$emit('change', 1)"
      >
        首页
      </button>
      <button
        class="pagination-btn"
        type="button"
        :disabled="loading || page <= 1"
        aria-label="上一页"
        @click="$emit('change', page - 1)"
      >
        <svg viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden="true">
          <path d="M10 3.5 5.5 8 10 12.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
        上一页
      </button>
      <span class="pagination-page">{{ totalPages != null ? `${page} / ${totalPages}` : page }}</span>
      <button
        class="pagination-btn"
        type="button"
        :disabled="loading || (totalPages != null ? page >= totalPages : !hasNext)"
        aria-label="下一页"
        @click="$emit('change', page + 1)"
      >
        下一页
        <svg viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden="true">
          <path d="M6 3.5 10.5 8 6 12.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
      <button
        v-if="totalPages != null"
        class="pagination-btn"
        type="button"
        :disabled="loading || page >= totalPages"
        aria-label="末页"
        @click="$emit('change', totalPages)"
      >
        末页
      </button>
      <form class="pagination-jump" @submit.prevent="submitJump">
        <span>跳至</span>
        <input
          v-model="jumpValue"
          class="pagination-input"
          type="number"
          min="1"
          :max="totalPages || undefined"
          inputmode="numeric"
          aria-label="跳转页码"
          :disabled="loading"
        />
        <span>页</span>
        <button class="pagination-btn" type="submit" :disabled="loading">跳转</button>
      </form>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  page: { type: Number, required: true },
  pageSize: { type: Number, default: 20 },
  total: { type: Number, default: null },
  hasNext: { type: Boolean, default: false },
  loading: { type: Boolean, default: false }
})

const emit = defineEmits(['change'])

const totalPages = computed(() =>
  props.total != null ? Math.max(1, Math.ceil(props.total / props.pageSize)) : null
)

const jumpValue = ref(String(props.page))

watch(
  () => props.page,
  (p) => {
    jumpValue.value = String(p)
  },
  { immediate: true }
)

function submitJump() {
  let n = parseInt(jumpValue.value, 10)
  if (!Number.isInteger(n) || n < 1) return
  if (totalPages.value != null) {
    n = Math.min(totalPages.value, n)
  }
  if (n !== props.page) {
    emit('change', n)
  } else {
    jumpValue.value = String(n)
  }
}
</script>
