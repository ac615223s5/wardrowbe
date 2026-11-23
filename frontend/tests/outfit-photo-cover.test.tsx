import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { OutfitCard } from '@/components/outfits/outfit-card'
import type { Outfit } from '@/lib/hooks/use-outfits'

vi.mock('@/lib/hooks/use-user', () => ({
  useUserToday: () => () => '2026-10-05',
}))

const base = {
  id: 'o1',
  scheduled_for: '2026-10-02',
  source: 'manual',
  occasion: 'casual',
  name: 'Brunch',
  items: [
    { id: 'i1', type: 'shirt', name: 'Blue shirt', thumbnail_url: '/shirt.jpg', image_url: '/shirt.jpg' },
  ],
}

function photo(id: string) {
  return {
    id,
    outfit_id: 'o1',
    position: 0,
    created_at: '2026-10-02T00:00:00Z',
    image_url: `/${id}.jpg`,
    thumbnail_url: `/${id}-thumb.jpg`,
    medium_url: `/${id}-medium.jpg`,
  }
}

describe('outfit card cover', () => {
  it('shows the first photo instead of the item grid', () => {
    const outfit = { ...base, photos: [photo('p1'), photo('p2')] }
    render(<OutfitCard outfit={outfit as unknown as Outfit} />)
    const images = screen.getAllByRole('img')
    expect(images).toHaveLength(1)
    expect(images[0].getAttribute('src')).toContain('p1-medium')
    expect(screen.queryByAltText('Blue shirt')).toBeNull()
  })

  it('falls back to the item grid when there are no photos', () => {
    render(<OutfitCard outfit={{ ...base, photos: [] } as unknown as Outfit} />)
    expect(screen.getByAltText('Blue shirt')).toBeInTheDocument()
  })
})
