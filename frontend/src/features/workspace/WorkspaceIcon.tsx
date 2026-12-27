const strokes = {
  home: 'M3 10l9-7 9 7v10H3z M9 20v-6h6v6',
  sparkles: 'M12 3l2.3 6.7L21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3z M19 3v4m-2-2h4',
  calendar: 'M4 6h16v15H4z M4 10h16 M8 3v5m8-5v5',
  pill: 'M7.1 19.9a4 4 0 01-5.7-5.7l11.3-11.3a4 4 0 015.7 5.7z M7 9l6 6',
  folder: 'M3 5h7l2 3h9v12H3z',
  activity: 'M2 12h5l3-8 4 15 3-7h5',
  pin: 'M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 0114 0z M14 10a2 2 0 11-4 0 2 2 0 014 0z',
  message: 'M4 4h16v12H9l-5 4z M8 8h8m-8 4h6',
  users: 'M2 20v-2a4 4 0 014-4h6a4 4 0 014 4v2 M13 7a4 4 0 11-8 0 4 4 0 018 0z M17 4a4 4 0 010 8m5 8v-2a4 4 0 00-3-4',
  settings: 'M8 4l1-2h6l1 2 2 1 2 1v4l2 2-2 2v4l-2 1-2 1-1 2H9l-1-2-2-1-2-1v-4l-2-2 2-2V6l2-1z M15 12a3 3 0 11-6 0 3 3 0 016 0z',
  clipboard: 'M8 5H5v16h14V5h-3 M8 3h8v5H8z M8 12h8m-8 4h6',
  search: 'M16 10a6 6 0 11-12 0 6 6 0 0112 0z M20 20l-5.5-5.5',
  bell: 'M4 17h16l-2-3V9a6 6 0 00-12 0v5z M10 20a2 2 0 004 0',
  menu: 'M3 6h18M3 12h18M3 18h18',
  chevron: 'M9 5l7 7-7 7',
  arrow: 'M4 12h15m-6-6 6 6-6 6',
  file: 'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6m-6 4h6',
  clock: 'M21 12a9 9 0 11-18 0 9 9 0 0118 0z M12 7v5l4 2',
  shield: 'M12 2l8 4v6c0 5-8 10-8 10s-8-5-8-10V6z M9 12l2 2 4-4',
  attach: 'M8 13l6-6a2 2 0 013 3l-8 8a4 4 0 01-6-6l9-9a6 6 0 018 8l-9 9',
  send: 'M3 3l18 9-18 9 3-9z M6 12h15',
}

export type IconName = keyof typeof strokes

export function WorkspaceIcon({ name }: { name: IconName }) {
  return <svg className="workspace-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={strokes[name]} /></svg>
}
