import { reactive } from 'vue'

// 不引入 UI 组件库，用一个很小的响应式队列实现全局消息提示
export const toastState = reactive({ items: [] })
let sequence = 0

export function removeToast(id) {
  const index = toastState.items.findIndex((item) => item.id === id)
  if (index >= 0) toastState.items.splice(index, 1)
}

function notify(message, type) {
  const id = ++sequence
  toastState.items.push({ id, message, type })
  setTimeout(() => removeToast(id), 3200)
}

export const toast = {
  success: (text) => notify(text, 'success'),
  error: (text) => notify(text, 'error'),
  info: (text) => notify(text, 'info'),
}
