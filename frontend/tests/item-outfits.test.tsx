import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ItemOutfits } from '@/components/item-outfits'

const calls = vi.hoisted(() => ({ filters: [] as unknown[] }))
const response = vi.hoisted(() => ({ data: undefined as unknown }))

vi.mock('@/lib/hooks/use-outfits', () => ({
  useOutfits: (filters: unknown) => {
    calls.filters.push(filters)
    return { data: response.data }
  },
}))

const outfit = (id: string, name: string, photos: unknown[] = []) => ({
  id,
  name,
  occasion: 'casual',
  items: [{ id: 'i1', type: 'shirt', name: 'Shirt', thumbnail_url: '/shirt.jpg', image_url: '/shirt.jpg' }],
  photos,
})

describe('item outfits', () => {
  it('asks only for outfits containing the item and links each one', () => {
    response.data = {
      outfits: [
        outfit('o1', 'Brunch', [{ id: 'p1', image_url: '/p1.jpg', thumbnail_url: '/p1-thumb.jpg' }]),
        outfit('o2', 'Office'),
      ],
      total: 2,
    }
    render(<ItemOutfits itemId="item-1" />)

    expect(calls.filters.at(-1)).toEqual({ item_id: 'item-1' })
    const links = screen.getAllByRole('link')
    expect(links.map((l) => l.getAttribute('href'))).toEqual([
      '/dashboard/outfits/o1',
      '/dashboard/outfits/o2',
    ])
    expect(screen.getByAltText('Brunch').getAttribute('src')).toContain('p1-thumb')
    expect(screen.getByAltText('Shirt')).toBeInTheDocument()
  })

  it('renders nothing when the item is in no outfit', () => {
    response.data = { outfits: [], total: 0 }
    const { container } = render(<ItemOutfits itemId="item-2" />)
    expect(container).toBeEmptyDOMElement()
  })
})
