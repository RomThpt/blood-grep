/** @typedef {import('@earendil-works/pi-coding-agent').ExtensionAPI} Pi */
/** @typedef {{mode:'literal'|'regex'|'files'|'semantic', query?:string, directory?:string, allowCk?:boolean}} Search */

/** @param {Pi['exec']} execute
 * @param {Search} input
 * @param {string} cwd
 * @param {AbortSignal} [signal] */
export async function search(execute, input, cwd, signal) {
  const {mode, query = '', directory = '.', allowCk = false} = input
  if (mode !== 'files' && !query.trim()) throw Error('A query is required')
  if (!directory.trim() || directory === '-') throw Error('Expected a directory')
  const semantic = mode === 'semantic'
  const args = mode === 'files' ? ['--no-config', '--files', '--', directory]
    : semantic ? ['--sem', '--limit', '5', '--', query, directory]
    : ['--no-config', '-n', ...(mode === 'literal' ? ['-F'] : []), '--', query, directory]
  const options = {cwd, signal, timeout: semantic ? 600000 : 15000, maxBuffer: 256 * 1024}
  let engine = 'bgrep'
  let result = await execute(engine, args, options)
  const missing = /spawn bgrep ENOENT|unrecognized flag '--sem'|cannot launch bgrep-sem/.test(result.stderr)
  const unsupported = mode === 'regex' && result.code === 2
  if (!signal?.aborted && !result.killed && !result.truncated &&
      (missing || unsupported) && (!semantic || allowCk)) {
    engine = semantic ? 'ck' : 'rg'
    const fallback = semantic
      ? ['--sem', '--limit', '5', '--jsonl', '--no-snippet', '--', query, directory] : args
    result = await execute(engine, fallback, options)
  }
  if (signal?.aborted) throw Error('Search cancelled')
  if (result.killed && !result.truncated) throw Error(engine + ' stopped or timed out')
  if (!result.truncated && (result.code > 1 || (result.code && result.stderr))) {
    throw Error(engine + ': ' + (result.stderr.trim().slice(0, 1000) || 'Search failed'))
  }
  const lines = result.stdout.trimEnd().split('\n')
  const text = lines.slice(0, 100).join('\n')
  const truncated = result.truncated || lines.length > 100 || text.length > 12000
  return {
    text: (text.slice(0, 12000) || 'No results') + (truncated ? '\nOutput limited. Narrow the search.' : ''),
    engine, truncated
  }
}

/** @param {Pi} pi */
export default async function registerSearch(pi) {
  const {Type} = await import('typebox')
  pi.registerTool({
    name: 'code_search',
    label: 'Code search',
    description: 'Search source code or list files under a directory. Only semantic mode updates a local index.',
    promptSnippet: 'Search code with bgrep or list project files',
    promptGuidelines: [
      'Use code_search first for text, regular expressions and file discovery. Use rg for unsupported flags.',
      'For concepts, prefer a short English phrase in semantic mode. Request permission before indexing. Only enable allowCk with permission for a separate ck index.'
    ],
    parameters: Type.Object({
      mode: Type.Union(['literal','regex','files','semantic'].map(value => Type.Literal(value))),
      query: Type.Optional(Type.String({description:'Required except in files mode'})),
      directory: Type.Optional(Type.String({description:'Defaults to the working directory'})),
      allowCk: Type.Optional(Type.Boolean({description:'Allow ck indexing if semantic bgrep is unavailable'}))
    }),
    async execute(_id, params, signal, _update, ctx) {
      const {text, ...details} = await search(pi.exec.bind(pi), /** @type {Search} */ (params), ctx.cwd, signal)
      return {content:[{type:'text', text}], details}
    }
  })
}
