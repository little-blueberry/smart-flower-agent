import { computed, reactive } from 'vue'

const ACCESS_KEY = 'plant_access_token'
const REFRESH_KEY = 'plant_refresh_token'
const USER_KEY = 'plant_user'

function readUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

const state = reactive({
  accessToken: localStorage.getItem(ACCESS_KEY) || '',
  refreshToken: localStorage.getItem(REFRESH_KEY) || '',
  user: readUser(),
})

export const authStore = {
  state,
  isLoggedIn: computed(() => Boolean(state.accessToken)),
  displayName: computed(
    () => state.user?.nickname || state.user?.username || '花卉爱好者',
  ),

  /** 登录和注册响应结构一致，共用此方法保存令牌和用户资料。 */
  setAuth(data) {
    state.accessToken = data.token.access_token
    state.refreshToken = data.token.refresh_token
    state.user = data.user
    localStorage.setItem(ACCESS_KEY, state.accessToken)
    localStorage.setItem(REFRESH_KEY, state.refreshToken)
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
  },

  setUser(user) {
    state.user = user
    localStorage.setItem(USER_KEY, JSON.stringify(user))
  },

  clear() {
    state.accessToken = ''
    state.refreshToken = ''
    state.user = null
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
    localStorage.removeItem(USER_KEY)
  },
}
