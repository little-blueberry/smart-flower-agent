import http from './http'

/** 先上传图片取得后端 URL，再把 URL 放入对话的 image_urls，避免发送大段 Base64。 */
export async function uploadImage(file) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('scene', 'chat')

  const data = await http.post('/api/v1/upload/image', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 30000,
  })
  return data.url
}
