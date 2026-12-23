// Speaking and listening, with the browser's own features. Works best in Chrome.

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition

export const canListen = Boolean(Recognition)
export const canSpeak = 'speechSynthesis' in window

export function listen({ onWords, onEnd }) {
  const ear = new Recognition()
  ear.lang = 'en-IN' // understands Indian English and most Hinglish
  ear.interimResults = true
  let words = ''
  ear.onresult = (event) => {
    words = Array.from(event.results, (result) => result[0].transcript).join('')
    onWords(words)
  }
  ear.onerror = (event) => { if (event.error === 'not-allowed') words = null }
  ear.onend = () => onEnd(words)
  ear.start()
  return () => ear.stop()
}

export function speak(text) {
  if (!canSpeak) return
  speechSynthesis.cancel()
  const speech = new SpeechSynthesisUtterance(text.replace(/₹(\d+)/g, '$1 rupees').replace('(yes / no)', ''))
  speech.lang = 'en-IN'
  speechSynthesis.speak(speech)
}

export const stopSpeaking = () => canSpeak && speechSynthesis.cancel()
