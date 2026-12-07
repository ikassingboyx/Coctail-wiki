/**
 * The home list as the user last left it ("/?spirit=gin&sort=easy"), so "All cocktails" on a drink page
 * goes back to that list rather than an unfiltered one. Kept for the visit only.
 */
let lastListUrl = '/'

export function rememberListUrl(search: string) {
  lastListUrl = search ? `/${search}` : '/'
}

export function listUrl(): string {
  return lastListUrl
}
