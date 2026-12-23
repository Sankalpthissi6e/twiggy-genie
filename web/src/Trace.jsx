// Shows what Genie did, in plain words. Opening a line shows the exact tool call.

const LABELS = {
  view_cart: 'Checked the cart',
  search_restaurants: 'Searched restaurants',
  get_menu: 'Read a menu',
  add_to_cart: 'Changed the cart',
  preview_order: 'Made a preview',
  place_order: 'Placed the order',
  track_order: 'Checked the order',
  cancel_order: 'Cancelled the order',
}

export default function Trace({ steps }) {
  if (!steps.length) return null
  return (
    <ul className="trace" aria-label="What Genie did">
      {steps.map((step) => (
        <li key={step.id} className={step.ok === false ? 'refused' : ''}>
          <details>
            <summary>
              {step.ok === false ? 'Stopped' : LABELS[step.tool]}
              <span>{step.summary ?? 'Working…'}</span>
            </summary>
            <code>{step.tool}({JSON.stringify(step.arguments)})</code>
          </details>
        </li>
      ))}
    </ul>
  )
}
