<script setup lang="ts">
import UBadge from '@nuxt/ui/components/Badge.vue'
import { computed } from 'vue'

import { badgeKind } from '../format'

const props = defineProps<{ group: 'processing' | 'item' | 'payment'; code: string; title: string }>()
const kind = computed(() => badgeKind(props.group, props.code))
</script>

<template>
  <UBadge
    :color="kind.color"
    variant="subtle"
    size="lg"
    class="max-w-full whitespace-normal"
  >
    <span aria-hidden="true">{{ kind.mark }}</span>
    {{ title }}
  </UBadge>
</template>
