/** Preferencias de vista de este navegador. Si el almacenamiento no está disponible, vale el valor por defecto. */
export function readPref<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(`papa:${key}`);
    return raw == null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback;
  }
}

export function writePref(key: string, value: unknown) {
  try {
    window.localStorage.setItem(`papa:${key}`, JSON.stringify(value));
  } catch {
    /* sin almacenamiento: la preferencia dura hasta recargar */
  }
}
