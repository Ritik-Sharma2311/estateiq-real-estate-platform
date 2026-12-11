/** `<img>` attributes that let the browser pick a small WebP instead of the full 1400px JPEG. */
export function photo(url: string | null | undefined, sizes: string) {
  const match = url?.match(/^\/photos\/([^/]+)\.jpg$/);
  if (!url || !match) return { src: url ?? undefined };
  const name = match[1];
  return {
    src: url,
    srcSet: `/photos/w480/${name}.webp 480w, /photos/w900/${name}.webp 900w, ${url} 1400w`,
    sizes,
    decoding: "async" as const,
  };
}
