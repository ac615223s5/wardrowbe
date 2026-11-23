'use client';

import Image from 'next/image';
import Link from 'next/link';
import { Layers } from 'lucide-react';
import { useTranslations } from 'next-intl';

import { useOutfits } from '@/lib/hooks/use-outfits';
import { useOutfitTitle } from '@/lib/hooks/use-outfit-title';
import { useTypeLabel } from '@/lib/hooks/use-translated-constants';
import { MAX_PAGE_SIZE } from '@/lib/pagination';
import type { Outfit } from '@/lib/types';

/** Outfits that include an item, each linking to its outfit page. */
export function ItemOutfits({ itemId }: { itemId: string }) {
  const t = useTranslations('wardrobe.itemDetail.view');
  const { data } = useOutfits({ item_id: itemId }, 1, MAX_PAGE_SIZE);
  const outfits = data?.outfits ?? [];

  if (outfits.length === 0) return null;

  return (
    <div className="space-y-2 pt-2 border-t">
      <div className="flex items-center gap-2 text-sm font-medium">
        <Layers className="h-4 w-4 text-muted-foreground" />
        {t('outfitsWithItem', { count: data?.total ?? outfits.length })}
      </div>
      <div className="flex gap-2 overflow-x-auto pb-1">
        {outfits.map((outfit) => (
          <OutfitTile key={outfit.id} outfit={outfit} />
        ))}
      </div>
    </div>
  );
}

function OutfitTile({ outfit }: { outfit: Outfit }) {
  const getTitle = useOutfitTitle();
  const typeLabel = useTypeLabel();
  const title = getTitle(outfit);
  const cover = outfit.photos?.[0];
  const thumbs = outfit.items.slice(0, 4);

  return (
    <Link href={`/dashboard/outfits/${outfit.id}`} className="group w-24 flex-shrink-0" title={title}>
      <div className="relative aspect-[3/4] rounded-md overflow-hidden border bg-muted">
        {cover ? (
          <Image
            src={cover.thumbnail_url || cover.image_url}
            alt={title}
            fill
            className="object-cover transition-transform group-hover:scale-105"
            sizes="96px"
          />
        ) : (
          <div className="absolute inset-0 grid grid-cols-2 gap-0.5 p-0.5">
            {thumbs.map((item, idx) => (
              <div key={`${item.id}-${idx}`} className="relative rounded-sm overflow-hidden bg-background">
                {item.thumbnail_url || item.image_url ? (
                  <Image
                    src={(item.thumbnail_url || item.image_url)!}
                    alt={item.name || typeLabel(item.type)}
                    fill
                    className="object-cover"
                    sizes="48px"
                  />
                ) : null}
              </div>
            ))}
          </div>
        )}
      </div>
      <p className="text-xs text-muted-foreground mt-1 truncate group-hover:text-foreground">
        {title}
      </p>
    </Link>
  );
}
