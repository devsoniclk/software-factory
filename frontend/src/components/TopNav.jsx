import { NavLink } from 'react-router-dom';
import { Search, Menu } from 'lucide-react';
import { useMobile } from '../hooks/useMobile';

export default function TopNav({ onSearchOpen, onMenuClick }) {
  const isMobile = useMobile();

  return (
    <header style={{
      height: 'var(--topnav-height)',
      background: 'var(--color-bg)',
      borderBottom: '1px solid var(--border)',
      display: 'flex',
      alignItems: 'center',
      flexShrink: 0,
      zIndex: 20,
      position: 'relative',
    }}>
      {/* Hamburger — mobile only */}
      {isMobile && (
        <button
          onClick={onMenuClick}
          style={{
            width: 48, height: '100%', flexShrink: 0,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: 'none', border: 'none', cursor: 'pointer',
            color: 'var(--text-secondary)',
            borderRight: '1px solid var(--border)',
          }}
          aria-label="Toggle navigation"
        >
          <Menu size={18} strokeWidth={1.5} />
        </button>
      )}

      {/* Logo — matches sidebar width on desktop */}
      <NavLink
        to="/"
        style={{
          width: isMobile ? 'auto' : 'var(--sidebar-width)',
          flexGrow: isMobile ? 1 : 0,
          flexShrink: 0,
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          padding: isMobile ? '0 14px' : '0 18px',
          textDecoration: 'none',
          borderRight: '1px solid var(--border)',
          height: '100%',
        }}
      >
        <div style={{
          width: 24, height: 24,
          background: '#0A0A0A',
          borderRadius: 6,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0,
        }}>
          <span style={{ color: '#fff', fontSize: 10, fontWeight: 800, letterSpacing: '-0.5px' }}>SF</span>
        </div>
        {!isMobile && (
          <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)', letterSpacing: '-0.2px' }}>
            Software Factory
          </span>
        )}
      </NavLink>

      {/* Spacer */}
      <div style={{ flex: 1 }} />

      {/* Right controls — search lives in the sidebar now (desktop); mobile keeps a quick-access icon since the sidebar is hidden behind the hamburger */}
      {isMobile && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '0 14px', flexShrink: 0 }}>
          <button
            onClick={onSearchOpen}
            style={{
              width: 36, height: 36, display: 'flex', alignItems: 'center', justifyContent: 'center',
              background: 'none', border: 'none', cursor: 'pointer',
              color: 'var(--text-secondary)', borderRadius: 8,
            }}
            aria-label="Search"
          >
            <Search size={18} strokeWidth={1.5} />
          </button>
        </div>
      )}
    </header>
  );
}
