export const COVER_EDGE = 800;
export const MAX_COVER_BYTES = 5 * 1024 * 1024;

export async function prepareCover(file: File): Promise<File> {
  if (typeof createImageBitmap !== "function" || typeof OffscreenCanvas === "undefined") return file;
  try {
    const bitmap = await createImageBitmap(file);
    const side = Math.min(bitmap.width, bitmap.height);
    const edge = Math.min(COVER_EDGE, side);
    const canvas = new OffscreenCanvas(edge, edge);
    const context = canvas.getContext("2d");
    if (!context) {
      bitmap.close();
      return file;
    }
    context.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, edge, edge);
    bitmap.close();
    const blob = await canvas.convertToBlob({ type: "image/webp", quality: 0.85 });
    if (blob.type !== "image/webp" || blob.size === 0) return file;
    const smaller = blob.size < file.size || file.size > MAX_COVER_BYTES || !file.type.startsWith("image/");
    return smaller ? new File([blob], "cover.webp", { type: "image/webp" }) : file;
  } catch {
    return file;
  }
}
