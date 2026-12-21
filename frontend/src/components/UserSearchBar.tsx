import { useEffect, useRef, useState } from 'react'

import NavIcon from './NavIcon'

type Props = {
  value: string
  onSearch: (value: string) => void
  delay?: number
  placeholder?: string
  label?: string
  id?: string
  maxLength?: number
  inputClassName?: string
}

// Debounced search field: typing searches after `delay`, Enter searches now.
export default function UserSearchBar({
  value,
  onSearch,
  delay = 300,
  placeholder = 'Search people…',
  label = 'Search people',
  id,
  maxLength = 50,
  inputClassName = 'ah-input rounded-xl pl-10',
}: Props) {
  const [text, setText] = useState(value)
  const onSearchRef = useRef(onSearch)
  onSearchRef.current = onSearch

  useEffect(() => {
    setText((current) => (current.trim() === value.trim() ? current : value))
  }, [value])

  useEffect(() => {
    if (text.trim() === value.trim()) return
    const t = window.setTimeout(() => onSearchRef.current(text.trim()), delay)
    return () => window.clearTimeout(t)
  }, [text, value, delay])

  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault()
        onSearch(text.trim())
      }}
      className="relative w-full"
    >
      {id && <label htmlFor={id} className="sr-only">{label}</label>}
      <NavIcon name="search" size={18} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-ink-dim" />
      <input
        id={id}
        type="search"
        value={text}
        maxLength={maxLength}
        autoComplete="off"
        onChange={(e) => setText(e.target.value)}
        placeholder={placeholder}
        aria-label={id ? undefined : label}
        className={inputClassName}
      />
    </form>
  )
}
