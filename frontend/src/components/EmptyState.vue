<template>
  <div class="empty-state" :class="{ 'empty-state--compact': compact }">
    <span class="empty-icon-ring" aria-hidden="true">
      <svg class="empty-icon" viewBox="0 0 24 24" fill="none">
        <path
          d="M4.5 8.5 12 4.5l7.5 4v7L12 19.5l-7.5-4v-7Z"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linejoin="round"
        />
        <path d="M4.5 8.5 12 12.5l7.5-4M12 12.5v7" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
      </svg>
    </span>
    <div class="empty-title">{{ title }}</div>
    <div v-if="description" class="empty-desc">{{ description }}</div>
    <div v-if="$slots.default" style="margin-top: 8px">
      <slot />
    </div>
  </div>
</template>

<script setup>
defineProps({
  title: { type: String, default: '暂无数据' },
  description: { type: String, default: '' },
  compact: { type: Boolean, default: false }
})
</script>
