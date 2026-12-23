// The bill on the right. It is one object that changes: cart, then preview, then live tracking.

const STEPS = [
  ['PLACED', 'Order placed'],
  ['ACCEPTED', 'Restaurant accepted'],
  ['PREPARING', 'Being cooked'],
  ['OUT_FOR_DELIVERY', 'On the way'],
  ['DELIVERED', 'Delivered'],
]

function Lines({ lines, onQuantity, busy }) {
  return (
    <ul className="lines">
      {lines.map((line) => (
        <li key={line.dish_id}>
          <span className="dish">{line.name}</span>
          {onQuantity ? (
            <span className="stepper">
              <button disabled={busy} aria-label={`One less ${line.name}`}
                onClick={() => onQuantity(line, line.quantity - 1)}>−</button>
              <b>{line.quantity}</b>
              <button disabled={busy || line.quantity >= 20} aria-label={`One more ${line.name}`}
                onClick={() => onQuantity(line, line.quantity + 1)}>+</button>
            </span>
          ) : <span>× {line.quantity}</span>}
          <span className="money">₹{line.line_total}</span>
        </li>
      ))}
    </ul>
  )
}

function Tracking({ order }) {
  const reached = order.timeline.map((step) => step.status)
  return (
    <>
      <p className="eta" aria-live="polite">
        {order.status === 'CANCELLED' ? 'Cancelled'
          : order.status === 'DELIVERED' ? 'Enjoy your meal'
            : <><strong>{order.minutes_left}</strong> min to go</>}
      </p>
      <ol className="steps">
        {STEPS.map(([status, label]) => (
          <li key={status} className={reached.includes(status) ? 'reached' : ''}
            aria-current={order.status === status ? 'step' : undefined}>{label}</li>
        ))}
        {order.status === 'CANCELLED' && <li className="reached">Cancelled</li>}
      </ol>
    </>
  )
}

export default function Bill({ cart, preview, order, usual, busy, onSay, onQuantity, onChange }) {
  const filled = cart?.lines.length > 0
  const shown = preview ?? cart

  if (!filled && order) {
    const open = ['PLACED', 'ACCEPTED', 'PREPARING'].includes(order.status)
    return (
      <div className="bill" key="tracking">
        <h2>{order.restaurant_name}</h2>
        <Tracking order={order} />
        <Lines lines={order.lines} />
        <p className="total">Total <span>₹{order.total}</span></p>
        <p className="small">To {order.address}</p>
        {open && <button className="link" disabled={busy}
          onClick={() => onSay('Cancel my order')}>Cancel order</button>}
      </div>
    )
  }

  if (!filled) {
    return (
      <div className="bill" key="empty">
        <h2>Your bill</h2>
        <p>Nothing here yet. Tell Genie what you feel like and the dish lands on this bill.</p>
        {usual && <button className="dark" disabled={busy}
          onClick={() => onSay(`My usual from ${usual}`)}>Order my usual from {usual}</button>}
      </div>
    )
  }

  return (
    <div className={preview ? 'bill ready' : 'bill'} key="cart">
      <h2>{shown.restaurant_name}</h2>
      <Lines lines={shown.lines} onQuantity={onQuantity} busy={busy} />
      <p className="total">Total <span>₹{shown.total}</span></p>
      <p className="small">
        About {shown.eta_min} min{preview && ` to ${preview.address}`}
      </p>
      {shown.warnings.map((warning) => <p key={warning} className="warning">{warning}</p>)}
      {preview ? (
        <>
          <button className="primary" disabled={busy} onClick={() => onSay('yes')}>
            {preview.again ? `Yes, place it for ₹${preview.total}` : `Place order for ₹${preview.total}`}
          </button>
          <button className="link" disabled={busy} onClick={onChange}>Change something</button>
        </>
      ) : (
        <button className="dark" disabled={busy} onClick={() => onSay('Check out')}>
          Review order
        </button>
      )}
    </div>
  )
}
