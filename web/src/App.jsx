import { useCallback, useEffect, useRef, useState } from 'react'
import {
  chat, followOrder, getCart, getOrders, getProfile, hasToken, logout, saveToken, setQuantity,
  whenLoggedOut,
} from './api.js'
import Bill from './Bill.jsx'
import ProfileDialog from './ProfileDialog.jsx'
import Trace from './Trace.jsx'
import { canListen, canSpeak, listen, speak, stopSpeaking } from './voice.js'
import Welcome from './Welcome.jsx'

const NEWS = {
  ACCEPTED: 'The restaurant accepted your order.',
  PREPARING: 'Your food is being cooked.',
  OUT_FOR_DELIVERY: 'Your food is on the way.',
  DELIVERED: 'Delivered. Enjoy your meal!',
  CANCELLED: 'Your order is cancelled.',
}

function ideas() {
  const hour = new Date().getHours()
  const now = hour < 11 ? 'A dosa for breakfast'
    : hour < 16 ? 'A light lunch under 250'
      : hour < 19 ? 'A crispy snack under 150'
        : 'A spicy dinner under 300 in 30 minutes'
  return [now, 'Kuch meetha under 200', 'Biryani for two']
}

// The chat survives a page refresh, but not a closed tab.
function load(key, empty) {
  try { return JSON.parse(sessionStorage.getItem(key)) ?? empty } catch { return empty }
}

export default function App() {
  const [loggedIn, setLoggedIn] = useState(hasToken())
  const enter = (token) => { saveToken(token); sessionStorage.clear(); setLoggedIn(true) }
  const leave = useCallback(() => { sessionStorage.clear(); setLoggedIn(false) }, [])
  useEffect(() => whenLoggedOut(leave), [leave])
  return loggedIn ? <Genie onLeave={leave} /> : <Welcome onToken={enter} />
}

function Genie({ onLeave }) {
  const [thread] = useState(() => load('thread', null) ?? crypto.randomUUID())
  const [messages, setMessages] = useState(() => load('messages', []))
  const [preview, setPreview] = useState(() => load('preview', null))
  const [profile, setProfile] = useState(null)
  const [cart, setCart] = useState(null)
  const [orders, setOrders] = useState([])
  const [order, setOrder] = useState(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(false)
  const [listening, setListening] = useState(false)
  const [aloud, setAloud] = useState(false)
  const [billOpen, setBillOpen] = useState(false)
  const input = useRef(null)
  const end = useRef(null)
  const stopListening = useRef(null)
  const lastStatus = useRef(null)

  useEffect(() => { sessionStorage.setItem('thread', JSON.stringify(thread)) }, [thread])
  useEffect(() => { sessionStorage.setItem('messages', JSON.stringify(messages.slice(-60))) }, [messages])
  useEffect(() => { sessionStorage.setItem('preview', JSON.stringify(preview)) }, [preview])
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [messages])

  const add = useCallback((message) => setMessages((all) =>
    [...all, { id: crypto.randomUUID(), text: '', steps: [], ...message }]), [])

  // Changes the newest message, which is the one Genie is writing.
  const change = useCallback((edit) => setMessages((all) =>
    [...all.slice(0, -1), edit(all[all.length - 1])]), [])

  useEffect(() => {
    Promise.all([getProfile(), getCart(), getOrders()]).then(([me, myCart, myOrders]) => {
      setProfile(me)
      setCart(myCart)
      setOrders(myOrders)
      if (!myCart.lines.length) setPreview(null)
      const latest = myOrders[0]
      if (latest && !['DELIVERED', 'CANCELLED'].includes(latest.status)) {
        lastStatus.current = latest.status
        setOrder(latest)
      }
    }).catch((error) => add({ from: 'news', text: error.message }))
  }, [add])

  // Follows the newest order. Each change of status is pushed into the chat.
  const followed = order?.order_id
  useEffect(() => {
    if (!followed) return
    const stop = new AbortController()
    followOrder(followed, (latest) => {
      setOrder(latest)
      if (latest.status !== lastStatus.current && NEWS[latest.status]) {
        add({ from: 'news', text: NEWS[latest.status] })
      }
      lastStatus.current = latest.status
    }, stop.signal).catch(() => {}) // the bill keeps the last known status
    return () => stop.abort()
  }, [followed, add])

  async function say(words) {
    const message = words.trim()
    if (!message || busy) return
    stopSpeaking()
    setBusy(true)
    setText('')
    add({ from: 'you', text: message })
    add({ from: 'genie' })
    let said = ''
    let asksAgain = false
    let newPreview = false
    try {
      await chat(thread, message, (name, data) => {
        if (name === 'token') {
          said += data.text
          change((m) => ({ ...m, text: m.text + data.text }))
        } else if (name === 'tool_call') {
          change((m) => ({ ...m, steps: [...m.steps, data] }))
        } else if (name === 'tool_result') {
          change((m) => ({ ...m, steps: m.steps.map((s) => s.id === data.id ? { ...s, ...data } : s) }))
        } else if (name === 'cart_changed') {
          setCart(data)
        } else if (name === 'preview') {
          newPreview = true
          setPreview(data)
          setCart(data)
          setBillOpen(true)
        } else if (name === 'confirm_again') {
          asksAgain = true
          setPreview((old) => old && { ...old, again: true })
        } else if (name === 'order_placed') {
          lastStatus.current = 'PLACED'
          getOrders().then((all) => { setOrders(all); setOrder(all[0]) }).catch(() => {})
        } else if (name === 'error') {
          said += data.message
          change((m) => ({ ...m, text: m.text + data.message }))
        }
      })
    } catch (error) {
      change((m) => ({ ...m, text: `${m.text} ${error.message}`.trim() }))
    }
    // Any answer without a new preview ends the old one: Genie no longer waits for a yes.
    if (!newPreview && !asksAgain) setPreview(null)
    if (aloud) speak(said)
    setBusy(false)
    input.current?.focus()
  }

  async function changeQuantity(line, quantity) {
    setBusy(true)
    try {
      setCart(await setQuantity(line.dish_id, quantity))
      setPreview(null) // the old price is gone, so the user must review again
    } catch (error) {
      add({ from: 'news', text: error.message })
    }
    setBusy(false)
  }

  function talk() {
    if (listening) return stopListening.current()
    stopSpeaking()
    setListening(true)
    stopListening.current = listen({
      onWords: setText,
      onEnd: (words) => {
        setListening(false)
        if (words === null) add({ from: 'news', text: 'The browser blocked the microphone. Allow it in the address bar, then try again.' })
        else if (words) say(words)
      },
    })
  }

  async function savedProfile(me) {
    setProfile(me)
    setEditing(false)
    setPreview(null)
    setCart(await getCart())
  }

  const leave = () => logout().catch(() => {}).finally(() => { saveToken(''); onLeave() })
  const count = cart?.lines.reduce((sum, line) => sum + line.quantity, 0) ?? 0
  const usual = orders.find((past) => past.status !== 'CANCELLED')?.restaurant_name

  return (
    <div className="app">
      <header>
        <img src="/leaf.svg" alt="" width="34" height="34" />
        <h1>Twiggy Genie</h1>
        {canSpeak && (
          <button className="link" aria-pressed={aloud}
            onClick={() => { stopSpeaking(); setAloud(!aloud) }}>
            {aloud ? 'Stop reading aloud' : 'Read aloud'}
          </button>
        )}
        {profile && (
          <button className="who" onClick={() => setEditing(true)}>
            <span className={`mark mark-${profile.diet}`} aria-hidden="true" />
            <span>{profile.city}{profile.allergens.length > 0
              && `, no ${profile.allergens.join(', ').replaceAll('_', ' ')}`}</span>
          </button>
        )}
      </header>

      <main className="chat">
        <div className="messages" role="log" aria-live="polite">
          {messages.length === 0 && (
            <div className="hello">
              <h2>What do you feel like eating?</h2>
              <p>Type or speak, in English or Hinglish. Your diet and allergies are already set.</p>
              <div className="ideas">
                {ideas().map((idea) => (
                  <button key={idea} disabled={busy} onClick={() => say(idea)}>{idea}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((message, index) => (
            <article key={message.id} className={message.from}>
              <Trace steps={message.steps} />
              {message.text ? <p>{message.text.trim()}</p>
                : busy && index === messages.length - 1 && <p className="thinking">Genie is looking…</p>}
            </article>
          ))}
          <div ref={end} />
        </div>

        <form className="composer" onSubmit={(event) => { event.preventDefault(); say(text) }}>
          <input ref={input} value={text} onChange={(event) => setText(event.target.value)}
            maxLength={1000} aria-label="Message to Genie" autoFocus
            placeholder={listening ? 'Listening…' : preview ? 'Say yes, or what to change' : 'Something spicy under ₹300'} />
          {canListen && (
            <button type="button" className={listening ? 'mic on' : 'mic'} onClick={talk}
              disabled={busy}>{listening ? 'Stop' : 'Speak'}</button>
          )}
          <button className="dark" disabled={busy || !text.trim()}>Send</button>
        </form>
      </main>

      <aside className={billOpen ? 'counter open' : 'counter'}>
        <button className="handle" aria-expanded={billOpen} onClick={() => setBillOpen(!billOpen)}>
          {count ? `${count} on the bill, ₹${cart.total}` : order ? 'Track your order' : 'Your bill'}
          <span>{billOpen ? 'Hide' : 'Show'}</span>
        </button>
        <Bill cart={cart} preview={preview} order={order} usual={usual} busy={busy}
          onSay={(words) => { setBillOpen(false); say(words) }} onQuantity={changeQuantity}
          onChange={() => { setBillOpen(false); input.current?.focus() }} />
      </aside>

      {editing && <ProfileDialog profile={profile} onSaved={savedProfile}
        onClose={() => setEditing(false)} onLogout={leave} />}
    </div>
  )
}
