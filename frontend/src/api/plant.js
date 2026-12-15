import http from './http'

export function getCategories() {
  return http.get('/api/v1/categories')
}

/** params 中的空值会被 axios 自动忽略，后端只接收有效筛选条件。 */
export function getPlants(params) {
  return http.get('/api/v1/plants', { params })
}

export function getPlantDetail(id) {
  return http.get(`/api/v1/plants/${id}`)
}
