// The food details of a user. Used for signing up and for editing the profile.

export const CITIES = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']

const DIETS = [
  ['veg', 'Vegetarian'],
  ['jain', 'Jain'],
  ['eggetarian', 'Eggetarian'],
  ['nonveg', 'Non-vegetarian'],
]

const ALLERGENS = [
  ['peanut', 'Peanut'], ['tree_nut', 'Tree nuts'], ['dairy', 'Dairy'], ['gluten', 'Gluten'],
  ['soy', 'Soy'], ['egg', 'Egg'], ['fish', 'Fish'], ['shellfish', 'Shellfish'],
]

export default function ProfileFields({ value, onChange }) {
  const set = (field) => (event) => onChange({ ...value, [field]: event.target.value })
  const known = ALLERGENS.map(([id]) => id)
  const extra = value.allergens.filter((name) => !known.includes(name)).map((name) => [name, name])

  const toggle = (name) => onChange({
    ...value,
    allergens: value.allergens.includes(name)
      ? value.allergens.filter((other) => other !== name)
      : [...value.allergens, name],
  })

  return (
    <>
      <fieldset>
        <legend>What do you eat?</legend>
        <div className="diets">
          {DIETS.map(([id, label]) => (
            <label key={id} className="diet">
              <input type="radio" name="diet" value={id} checked={value.diet === id}
                onChange={set('diet')} />
              <span className={`mark mark-${id}`} aria-hidden="true" />
              {label}
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend>What must Genie avoid?</legend>
        <div className="allergens">
          {[...ALLERGENS, ...extra].map(([id, label]) => (
            <label key={id} className="allergen">
              <input type="checkbox" checked={value.allergens.includes(id)}
                onChange={() => toggle(id)} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="pair">
        <label>City
          <select value={value.city} onChange={set('city')}>
            {CITIES.map((city) => <option key={city}>{city}</option>)}
          </select>
        </label>
        <label>Usual budget (₹)
          <input type="number" min="1" max="100000" inputMode="numeric" value={value.budget}
            onChange={set('budget')} placeholder="No limit" />
        </label>
      </div>

      <label>Delivery address
        <input value={value.address} onChange={set('address')} minLength={3} maxLength={200}
          placeholder="Flat, street, area" autoComplete="street-address" />
      </label>
    </>
  )
}

// The form keeps text, the server wants a number or nothing.
export const forServer = ({ budget, address, ...rest }) => ({
  ...rest,
  budget: budget === '' || budget === null ? null : Number(budget),
  ...(address?.trim() && { address: address.trim() }),
})
