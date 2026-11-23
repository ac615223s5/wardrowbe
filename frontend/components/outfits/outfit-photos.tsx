'use client';

import Image from 'next/image';
import { Camera, Loader2, Plus, X } from 'lucide-react';
import { useTranslations } from 'next-intl';
import { toast } from 'sonner';

import { Card, CardContent } from '@/components/ui/card';
import { getErrorMessage } from '@/lib/api';
import { useAddOutfitPhoto, useDeleteOutfitPhoto } from '@/lib/hooks/use-outfits';
import { ACCEPTED_IMAGE_INPUT } from '@/lib/image-types';
import { useLightbox } from '@/lib/lightbox-context';
import type { Outfit } from '@/lib/types';

// Mirrors MAX_OUTFIT_PHOTOS in backend/app/config.py; the server enforces the real limit.
const MAX_OUTFIT_PHOTOS = 10;

export function OutfitPhotos({ outfit }: { outfit: Outfit }) {
  const t = useTranslations('outfits.photos');
  const photos = outfit.photos ?? [];
  const addPhoto = useAddOutfitPhoto();
  const deletePhoto = useDeleteOutfitPhoto();
  const lightbox = useLightbox();

  const openAt = (index: number) =>
    lightbox.open(
      photos.map((p) => ({ uri: p.image_url, placeholderUri: p.thumbnail_url ?? undefined })),
      index
    );

  const handleFiles = async (files: File[]) => {
    const room = MAX_OUTFIT_PHOTOS - photos.length;
    for (const file of files.slice(0, Math.max(room, 0))) {
      try {
        await addPhoto.mutateAsync({ outfitId: outfit.id, file });
      } catch (error) {
        toast.error(getErrorMessage(error, t('uploadFailed')));
        return;
      }
    }
  };

  return (
    <Card>
      <CardContent className="p-4">
        <h2 className="text-sm font-semibold text-muted-foreground mb-3 uppercase tracking-wide">
          {t('title', { count: photos.length })}
        </h2>
        {photos.length === 0 && (
          <p className="text-sm text-muted-foreground mb-3">{t('empty')}</p>
        )}
        <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-5 gap-3">
          {photos.map((photo, idx) => (
            <div key={photo.id} className="relative aspect-[3/4] rounded-lg overflow-hidden border bg-muted">
              <button
                type="button"
                className="absolute inset-0"
                onClick={() => openAt(idx)}
                aria-label={t('view')}
              >
                <Image
                  src={photo.medium_url || photo.thumbnail_url || photo.image_url}
                  alt=""
                  fill
                  className="object-cover"
                  sizes="(max-width: 640px) 33vw, 20vw"
                />
              </button>
              {idx === 0 && photos.length > 1 && (
                <span className="absolute bottom-1 left-1 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-medium text-white">
                  {t('cover')}
                </span>
              )}
              <button
                type="button"
                className="absolute top-1 right-1 rounded-full bg-black/60 p-1 text-white hover:bg-destructive"
                title={t('delete')}
                aria-label={t('delete')}
                disabled={deletePhoto.isPending}
                onClick={() =>
                  deletePhoto.mutate(
                    { outfitId: outfit.id, photoId: photo.id },
                    { onError: (error) => toast.error(getErrorMessage(error, t('deleteFailed'))) }
                  )
                }
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          ))}
          {photos.length < MAX_OUTFIT_PHOTOS && (
            <label className="aspect-[3/4] rounded-lg border-2 border-dashed border-muted-foreground/30 flex flex-col items-center justify-center gap-1 cursor-pointer hover:border-primary/50 text-muted-foreground">
              {addPhoto.isPending ? (
                <Loader2 className="h-5 w-5 animate-spin" />
              ) : (
                <>
                  {photos.length === 0 ? <Camera className="h-5 w-5" /> : <Plus className="h-5 w-5" />}
                  <span className="text-xs">{t('add')}</span>
                </>
              )}
              <input
                type="file"
                accept={ACCEPTED_IMAGE_INPUT}
                multiple
                className="hidden"
                disabled={addPhoto.isPending}
                onChange={(e) => {
                  const files = Array.from(e.target.files ?? []);
                  e.target.value = '';
                  void handleFiles(files);
                }}
              />
            </label>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
