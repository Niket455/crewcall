/**
 * The values of `after` that differ from `before`, for PATCH requests.
 *
 * `before` must be what the form showed when it was opened, not the latest data. Someone else may
 * have changed another field since, and comparing with that (or sending every field) would
 * quietly put their old value back.
 */
export function onlyChanged<T extends object>(before: T, after: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(after).filter(([field, value]) => value !== before[field as keyof T]),
  ) as Partial<T>;
}
