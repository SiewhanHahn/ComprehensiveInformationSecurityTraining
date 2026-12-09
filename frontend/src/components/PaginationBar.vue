<template>
  <div class="pagination">
    <div class="pagination-info" aria-live="polite">
      第 {{ page }} 页 · 每页 {{ pageSize }} 条
    </div>
    <div class="pagination-controls">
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
      <span class="pagination-page">{{ page }}</span>
      <button
        class="pagination-btn"
        type="button"
        :disabled="loading || !hasNext"
        aria-label="下一页"
        @click="$emit('change', page + 1)"
      >
        下一页
        <svg viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden="true">
          <path d="M6 3.5 10.5 8 6 12.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
    </div>
  </div>
</template>

<script setup>
defineProps({
  page: { type: Number, required: true },
  pageSize: { type: Number, default: 20 },
  hasNext: { type: Boolean, default: false },
  loading: { type: Boolean, default: false }
})

defineEmits(['change'])
</script>
