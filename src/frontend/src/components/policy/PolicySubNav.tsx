import { NavLink } from 'react-router'

const subLinks = [
  { to: '/admin/policy', label: 'Policy & CEAB review', end: true },
  { to: '/admin/policy/checks', label: 'All checks & PDF audit', end: false },
  { to: '/admin/policy/references', label: 'Reference PDFs', end: false },
]

function subNavClass({ isActive }: { isActive: boolean }) {
  return [
    'rounded-md px-3 py-1.5 text-sm font-medium transition',
    isActive
      ? 'bg-mcmaster-maroon text-white'
      : 'border border-cas-border bg-white text-cas-ink hover:border-mcmaster-maroon/50',
  ].join(' ')
}

function PolicySubNav() {
  return (
    <nav
      aria-label="Policy & CEAB sections"
      className="mb-6 flex flex-wrap items-center gap-2"
    >
      {subLinks.map((item) => (
        <NavLink key={item.to} to={item.to} end={item.end} className={subNavClass}>
          {item.label}
        </NavLink>
      ))}
    </nav>
  )
}

export default PolicySubNav
