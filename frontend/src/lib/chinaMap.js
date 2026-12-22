import echarts from './echarts'

let chinaMapPromise = null
let worldLandPromise = null

// 懒加载中国地图 GeoJSON 并注册；失败时记住失败结果，避免反复请求
export function ensureChinaMap() {
  if (!chinaMapPromise) {
    chinaMapPromise = import('../assets/china.json')
      .then((mod) => {
        echarts.registerMap('china', mod.default || mod)
      })
      .catch((err) => {
        chinaMapPromise = null
        throw err
      })
  }
  return chinaMapPromise
}

// 懒加载无国界全球陆地轮廓 GeoJSON（仅陆地海岸线，不含国家边界）
export function ensureWorldLandMap() {
  if (!worldLandPromise) {
    worldLandPromise = import('../assets/world-land.json')
      .then((mod) => {
        echarts.registerMap('world-land', mod.default || mod)
      })
      .catch((err) => {
        worldLandPromise = null
        throw err
      })
  }
  return worldLandPromise
}
