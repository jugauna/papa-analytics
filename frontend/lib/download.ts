/** Hace que el navegador guarde un archivo armado en memoria. */
export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function saveJson(data: unknown, filename: string, type = "application/json") {
  saveBlob(new Blob([JSON.stringify(data, null, 2)], { type }), filename);
}
