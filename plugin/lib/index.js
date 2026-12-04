import { readFileSync } from 'node:fs'
import { existsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { load } from 'js-yaml'

export const name = 'dsh-gongwen-skill'
export const inject = ['agentPresets']

function loadConfig(root) {
  const configPath = join(root, 'config.json')
  if (existsSync(configPath)) {
    try {
      return JSON.parse(readFileSync(configPath, 'utf8'))
    } catch {
      // 配置损坏时回退默认值
    }
  }
  const home = process.env.DSH_HOME || join(process.env.USERPROFILE || process.env.HOME || '', '.dsh')
  return {
    workspace: process.env.GONGWEN_WORKSPACE || '公文写作工作区',
    dshHome: home,
  }
}

function replaceAll(value, map) {
  if (typeof value === 'string') {
    let s = value
    for (const [k, v] of Object.entries(map)) s = s.split(k).join(v)
    return s
  }
  if (Array.isArray(value)) return value.map((v) => replaceAll(v, map))
  if (value && typeof value === 'object') {
    const out = {}
    for (const [k, v] of Object.entries(value)) out[k] = replaceAll(v, map)
    return out
  }
  return value
}

export async function apply(ctx) {
  const root = dirname(dirname(fileURLToPath(import.meta.url)))
  const presetDir = join(root, 'presets', 'gongwen')
  const metadata = load(readFileSync(join(presetDir, 'preset.yml'), 'utf8'))
  const plugins = load(readFileSync(join(presetDir, 'agent.cordis.yml'), 'utf8'))

  if (!Array.isArray(plugins) || plugins.length === 0) {
    throw new Error('dsh-gongwen-skill: agent.cordis.yml 必须是非空插件数组')
  }

  const config = loadConfig(root)
  const map = { '{{DSH_HOME}}': config.dshHome, '{{WORKSPACE}}': config.workspace }
  const resolved = replaceAll(plugins, map)

  for (const entry of resolved) {
    if (entry?.name === '@deepseek-ai/dsh-skill-filesystem') {
      entry.config = { ...entry.config, customSkillDirs: [join(root, 'skills')] }
    }
  }

  await ctx.agentPresets.register({
    ...metadata,
    id: 'gongwen',
    order: 16,
    plugins: resolved,
  })
}
