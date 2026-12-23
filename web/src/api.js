// Everything the web app asks the server for. No rules live here: the server decides what is safe.

const SITE = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

let token = localStorage.getItem('token') || ''
let onLoggedOut = () => {}

export const hasToken = () => Boolean(token)
export const whenLoggedOut = (action) => { onLoggedOut = action }

export function saveToken(value) {
  token = value
  if (value) localStorage.setItem('token', value)
  else localStorage.removeItem('token')
}

async function request(path, options = {}) {
  let reply
  try {
    reply = await fetch(SITE + path, {
      ...options,
      headers: {
        ...(options.body && { 'Content-Type': 'application/json' }),
        ...(token && { Authorization: `Bearer ${token}` }),
      },
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error(`Cannot reach the Twiggy server at ${SITE}. Try again in a minute.`)
  }
  if (reply.ok) return reply
  const problem = await reply.json().catch(() => ({}))
  if (reply.status === 401 && token) {
    saveToken('')
    onLoggedOut()
  }
  throw new Error([problem.message, problem.suggestion].filter(Boolean).join(' ')
    || 'That did not work. Try again.')
}

const read = async (path) => (await request(path)).json()
const send = async (path, body, method = 'POST') =>
  (await request(path, { method, body: JSON.stringify(body) })).json()

export const signup = (details) => send('/api/auth/signup', details)
export const login = (email, password) => send('/api/auth/login', { email, password })
export const logout = () => request('/api/auth/logout', { method: 'POST' })
export const demoUser = () => send('/api/eval/token',
  { diet: 'veg', allergens: ['peanut'], city: 'Bengaluru', budget: 500 })
export const getProfile = () => read('/api/me')
export const saveProfile = (changes) => send('/api/me', changes, 'PATCH')
export const getCart = () => read('/api/cart')
export const setQuantity = (dishId, quantity) =>
  send('/api/cart/items', { dish_id: dishId, quantity, mode: 'set' })
export const getOrders = async () => (await read('/api/orders')).orders

// Reads a live stream of events. Calls onEvent(name, data) for each one, as it arrives.
async function readEvents(reply, onEvent) {
  const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader()
  let waiting = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) return
    waiting += value
    const blocks = waiting.split('\n\n')
    waiting = blocks.pop() // the last block may still be incomplete
    for (const block of blocks) {
      const [first, second] = block.split('\n')
      onEvent(first.replace('event: ', ''), JSON.parse(second.replace('data: ', '')))
    }
  }
}

export async function chat(threadId, message, onEvent) {
  const reply = await request('/agent/chat', {
    method: 'POST', body: JSON.stringify({ thread_id: threadId, message }),
  })
  await readEvents(reply, onEvent)
}

export async function followOrder(orderId, onStatus, signal) {
  const reply = await request(`/api/orders/${orderId}/events`, { signal })
  await readEvents(reply, (_, order) => onStatus(order))
}
