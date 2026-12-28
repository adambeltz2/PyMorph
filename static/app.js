/* PyMorph Studio - browser interface for the local Python engine. */
'use strict';

const DATA_EXTS = ['.csv', '.tsv', '.txt', '.json', '.xml', '.parquet', '.xlsx', '.xlsm'];
const PROJECT_EXTS = ['.pymorph'];
const DEMO_PATH = 'examples/regional_sales.pymorph';
const PREVIEW_LIMIT = 250;
const PREVIEW_LIMIT_OPTIONS = [250, 500, 1000, 2000];
const UNDO_LIMIT = 60;
const UNDO_IDLE_MS = 650;

const ICONS = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  play: '<path d="M8 5.1v13.8L19.2 12 8 5.1Z" fill="currentColor" stroke="none"/>',
  save: '<path d="M5 4h11l3 3v13H5V4Z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
  filePlus: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z"/><path d="M14 3v6h6M12 12v6M9 15h6"/>',
  upload: '<path d="M12 15V4m0 0L7.5 8.5M12 4l4.5 4.5"/><path d="M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
  download: '<path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
  filter: '<path d="M3.5 5h17l-6.5 7.5V19l-4 1.5v-8L3.5 5Z"/>',
  columns: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/>',
  tag: '<path d="M3 11V4h7l10 10-7 7L3 11Z"/><circle cx="7.5" cy="8.5" r="1.3" fill="currentColor" stroke="none"/>',
  formula: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9h4M9 9v6M7 15h4M13.5 9.5l4 5m0-5-4 5"/>',
  sort: '<path d="M8 4v16m0 0-3.5-3.5M8 20l3.5-3.5M16 20V4m0 0-3.5 3.5M16 4l3.5 3.5"/>',
  sigma: '<path d="M18 5H6l6 7-6 7h12"/>',
  join: '<circle cx="9" cy="12" r="5.5"/><circle cx="15" cy="12" r="5.5"/>',
  union: '<path d="M4 6h16M4 12h16M4 18h9"/><path d="M17.5 15v6m-3-3h6"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
  arrowUp: '<path d="M12 19V5m0 0-5.5 5.5M12 5l5.5 5.5"/>',
  arrowDown: '<path d="M12 5v14m0 0-5.5-5.5M12 19l5.5-5.5"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V13M12 16.2v.3"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.7v.3"/>',
  table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M9 9v11"/>',
  database: '<ellipse cx="12" cy="5.5" rx="7.5" ry="3"/><path d="M4.5 5.5v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-6"/><path d="M4.5 11.5v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-6"/>',
  api: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3Z"/>',
  databaseExport: '<ellipse cx="10.5" cy="5.5" rx="6.5" ry="2.7"/><path d="M4 5.5v5c0 1.4 2.9 2.6 6.5 2.6s6.5-1.2 6.5-2.6v-5"/><path d="M4 10.5v5c0 1.4 2.9 2.6 6.5 2.6"/><path d="M18.5 12.5v8m0 0-2.7-2.7M18.5 20.5l2.7-2.7"/>',
  edit: '<path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3Z"/><path d="m14 8 3 3"/>',
  sparkles: '<path d="m12 3 1.6 4.9L18.5 9.5l-4.9 1.6L12 16l-1.6-4.9L5.5 9.5l4.9-1.6L12 3ZM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z"/>',
  fileText: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16M20 20v-4h-4"/>',
  folderUp: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/><path d="M12 16v-5m0 0-2.5 2.5M12 11l2.5 2.5"/>',
  home: '<path d="m3.5 11 8.5-7.5 8.5 7.5M5.5 9.5V20h13V9.5M10 20v-5.5h4V20"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.2a2.5 2.5 0 1 1 3.7 2.2c-.9.5-1.3 1-1.3 2M12 16.5v.3"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h9a6 6 0 0 1 0 12h-3"/>',
  redo: '<path d="m15 14 5-5-5-5"/><path d="M20 9h-9a6 6 0 0 0 0 12h3"/>',
  code: '<path d="m8 7-5 5 5 5M16 7l5 5-5 5M13.5 5l-3 14"/>',
  pivot: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9.5h18M3 15h18M9.5 4v16"/>',
  unpivot: '<path d="M4 5h16M4 11h16M4 19h7"/><path d="M15 16l3 3-3 3M18 19h-4"/>',
  send: '<path d="M21 3 10.5 13.5M21 3l-7 18-3.5-7.5L3 10l18-7Z"/>',
  split: '<path d="M4 6h6l4 6-4 6H4"/><path d="M14 6h6M14 18h6M14 12h6"/>',
  merge: '<path d="M4 6h5l5 6-5 6H4"/><path d="M13 12h7m0 0-2.5-2.5M20 12l-2.5 2.5"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 9.5h17M8 3v4M16 3v4M8 13h3M8 16.5h6"/>',
  trophy: '<path d="M8 4h8v5a4 4 0 0 1-8 0V4Z"/><path d="M8 6H5v1.5A2.5 2.5 0 0 0 7.5 10M16 6h3v1.5A2.5 2.5 0 0 1 16.5 10M12 13v4M8.5 20h7M10 17h4"/>',
  shield: '<path d="M12 3 5 6v5.5c0 4.2 2.9 7.6 7 9.5 4.1-1.9 7-5.3 7-9.5V6l-7-3Z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 1.8"/>',
  clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 10h6M9 14h4"/>',
  history: '<path d="M3.5 12a8.5 8.5 0 1 0 2.5-6L3.5 8.5M3.5 4v4.5H8"/><path d="M12 8v4.5l3 1.8"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 8-8 2 2-2 2 1.5 1.5-2 2L17 10l-2 2"/>',
  contrast: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 0 0 18V3Z" fill="currentColor" stroke="none"/>',
  zoomIn: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5M11 8.5v5M8.5 11h5"/>',
  zoomOut: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5M8.5 11h5"/>',
  fit: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  layout: '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5"/><rect x="3" y="13" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/>',
  package: '<path d="M12 3 4 7v10l8 4 8-4V7l-8-4Z"/><path d="M4 7l8 4 8-4M12 11v10"/>',
  plugin: '<path d="M10 3h4v3.2a2 2 0 1 0 0 3.6V10h3a2 2 0 1 1 0 4h-3v3h-3.2a2 2 0 1 0-3.6 0H7a1 1 0 0 1-1-1v-2.2a2 2 0 1 1 0-3.6V5a1 1 0 0 1 1-1h3V3Z"/>'
};

function icon(name, size = 18) {
  const body = ICONS[name] || ICONS.help;
  return `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

function hydrateIcons(root = document) {
  root.querySelectorAll('[data-icon]').forEach((el) => {
    if (el.dataset.hydrated === '1') return;
    el.innerHTML = icon(el.dataset.icon, Number(el.dataset.size || 18));
    el.classList.add('ico');
    el.dataset.hydrated = '1';
  });
}

const TYPE_META = {
  source: { label: 'Load file', addTitle: 'Load a file', group: 'INPUT', icon: 'upload', color: '#0e7490', bg: '#e0f2fe', desc: 'Read CSV, TSV, JSON, XML, Parquet, or Excel data.' },
  database: { label: 'Database query', addTitle: 'Load from database', group: 'INPUT', icon: 'database', color: '#1e40af', bg: '#dbeafe', desc: 'Run SQL or pick a table from a saved SQLite, DuckDB, or PostgreSQL connection.' },
  api: { label: 'Load from API', addTitle: 'Load from API', group: 'INPUT', icon: 'api', color: '#6d28d9', bg: '#ede9fe', desc: 'Call a web API (GET, POST, PUT, PATCH, DELETE) and read JSON, XML, or CSV.' },
  filter: { label: 'Filter rows', addTitle: 'Filter rows', group: 'TRANSFORM', icon: 'filter', color: '#c2410c', bg: '#ffedd5', desc: 'Keep rows that match one or more conditions.' },
  select: { label: 'Choose columns', addTitle: 'Choose columns', group: 'TRANSFORM', icon: 'columns', color: '#0369a1', bg: '#e0f2fe', desc: 'Keep only the columns you need, in your order.' },
  rename: { label: 'Rename columns', addTitle: 'Rename columns', group: 'TRANSFORM', icon: 'tag', color: '#0f766e', bg: '#ccfbf1', desc: 'Give columns clearer names.' },
  derive: { label: 'Add / edit column', addTitle: 'Add or edit a column', group: 'TRANSFORM', icon: 'formula', color: '#6d28d9', bg: '#ede9fe', desc: 'Calculate a new column or replace an existing one.' },
  sql: { label: 'SQL query', addTitle: 'Run a SQL query', group: 'TRANSFORM', icon: 'code', color: '#4338ca', bg: '#e0e7ff', desc: 'Run one SELECT over the previous step with DuckDB. The step is named input.' },
  sort: { label: 'Sort rows', addTitle: 'Sort rows', group: 'TRANSFORM', icon: 'sort', color: '#1d4ed8', bg: '#dbeafe', desc: 'Order rows by one or more columns.' },
  aggregate: { label: 'Summarize', addTitle: 'Summarize rows', group: 'TRANSFORM', icon: 'sigma', color: '#0f766e', bg: '#d1fae5', desc: 'Group rows and calculate totals, counts, and averages.' },
  pivot: { label: 'Pivot columns', addTitle: 'Pivot rows into columns', group: 'TRANSFORM', icon: 'pivot', color: '#a21caf', bg: '#fae8ff', desc: 'Turn the values of one column into new columns.' },
  unpivot: { label: 'Unpivot columns', addTitle: 'Unpivot columns into rows', group: 'TRANSFORM', icon: 'unpivot', color: '#9a3412', bg: '#ffedd5', desc: 'Turn several columns into column name and value rows.' },
  join: { label: 'Join tables', addTitle: 'Join two tables', group: 'TRANSFORM', icon: 'join', color: '#be185d', bg: '#fce7f3', desc: 'Match rows from this step with an earlier step.' },
  union: { label: 'Append rows', addTitle: 'Append rows', group: 'TRANSFORM', icon: 'union', color: '#7c3aed', bg: '#ede9fe', desc: 'Add the rows from an earlier step below these rows.' },
  dedupe: { label: 'Remove duplicates', addTitle: 'Remove duplicate rows', group: 'TRANSFORM', icon: 'copy', color: '#475569', bg: '#e2e8f0', desc: 'Keep the first or last copy of repeated rows.' },
  split: { label: 'Split column', addTitle: 'Split a column into parts', group: 'TRANSFORM', icon: 'split', color: '#0e7490', bg: '#cffafe', desc: 'Split text by a delimiter into several columns.' },
  merge: { label: 'Merge columns', addTitle: 'Merge columns into one', group: 'TRANSFORM', icon: 'merge', color: '#0f766e', bg: '#ccfbf1', desc: 'Join values from two or more columns with a separator.' },
  date: { label: 'Format dates', addTitle: 'Parse and format dates', group: 'TRANSFORM', icon: 'calendar', color: '#b45309', bg: '#fef3c7', desc: 'Read date text and write it in another format.' },
  top_n: { label: 'Top N rows', addTitle: 'Keep top N rows', group: 'TRANSFORM', icon: 'trophy', color: '#a16207', bg: '#fef9c3', desc: 'Keep the highest or lowest rows, overall or per group.' },
  date_math: { label: 'Date math', addTitle: 'Add or subtract dates', group: 'TRANSFORM', icon: 'calendar', color: '#b45309', bg: '#fef3c7', desc: 'Add or subtract time from a date column, or find the days between two dates.' },
  regex_extract: { label: 'Regex extract', addTitle: 'Extract text with a pattern', group: 'TRANSFORM', icon: 'search', color: '#0e7490', bg: '#cffafe', desc: 'Read part of a text value with a regular expression.' },
  fill_empty: { label: 'Fill empty values', addTitle: 'Fill empty values', group: 'TRANSFORM', icon: 'edit', color: '#0369a1', bg: '#e0f2fe', desc: 'Replace empty cells with a value, another column, or the nearest value.' },
  rank: { label: 'Rank rows', addTitle: 'Add a rank or row number', group: 'TRANSFORM', icon: 'trophy', color: '#a16207', bg: '#fef9c3', desc: 'Number rows with row number, rank, or dense rank, overall or per group.' },
  running_total: { label: 'Running total', addTitle: 'Add a running total', group: 'TRANSFORM', icon: 'sigma', color: '#0f766e', bg: '#d1fae5', desc: 'Add up a number column row by row, resetting for each group.' },
  clean_text: { label: 'Clean text', addTitle: 'Clean text values', group: 'TRANSFORM', icon: 'sparkles', color: '#6d28d9', bg: '#ede9fe', desc: 'Trim spaces, fix spacing, change case, and find and replace text.' },
  plugin: { label: 'Plugin step', addTitle: 'Run a custom Python step', group: 'TRANSFORM', icon: 'plugin', color: '#7c3aed', bg: '#f3e8ff', desc: 'Run a custom Python transform from a file in the project folder.' },
  check: { label: 'Check data', addTitle: 'Check data quality', group: 'CHECK', icon: 'shield', color: '#047857', bg: '#d1fae5', desc: 'Stop the run when row counts, empty values, duplicates, or allowed values fail.' },
  export: { label: 'Export file', addTitle: 'Export a file', group: 'OUTPUT', icon: 'download', color: '#15803d', bg: '#dcfce7', desc: 'Write the result to CSV, TSV, JSON, Parquet, or Excel when you press Run.' },
  db_export: { label: 'Export to database', addTitle: 'Export to database', group: 'OUTPUT', icon: 'databaseExport', color: '#15803d', bg: '#dcfce7', desc: 'Write the result to a SQLite, DuckDB, or PostgreSQL table when you press Run.' },
  api_export: { label: 'Send to API', addTitle: 'Send rows to an API', group: 'OUTPUT', icon: 'send', color: '#15803d', bg: '#dcfce7', desc: 'Send the result rows as JSON to a saved API connection when you press Run.' }
};

const ADD_ORDER = [
  { group: 'INPUT', types: ['source', 'database', 'api'] },
  { group: 'TRANSFORM', types: ['filter', 'select', 'rename', 'derive', 'sql', 'sort', 'aggregate', 'pivot', 'unpivot', 'split', 'merge', 'date', 'top_n', 'join', 'union', 'dedupe', 'clean_text', 'regex_extract', 'fill_empty', 'date_math', 'rank', 'running_total', 'plugin'] },
  { group: 'CHECK', types: ['check'] },
  { group: 'OUTPUT', types: ['export', 'db_export', 'api_export'] }
];

const FALLBACK_META = { label: 'Step', addTitle: 'Unknown step', group: 'STEP', icon: 'help', color: '#475569', bg: '#e2e8f0', desc: 'This step type is not supported.' };

const FILTER_OPERATORS = [
  ['eq', 'equals'], ['neq', 'does not equal'], ['contains', 'contains'], ['not_contains', 'does not contain'],
  ['starts_with', 'starts with'], ['ends_with', 'ends with'], ['gt', 'is greater than'], ['gte', 'is greater than or equal to'],
  ['lt', 'is less than'], ['lte', 'is less than or equal to'], ['is_empty', 'is empty'], ['not_empty', 'is not empty'],
  ['in', 'is one of'], ['not_in', 'is not one of']
];
const FILTER_OP_LABEL = Object.fromEntries(FILTER_OPERATORS);
const FILTER_OP_ITEMS = FILTER_OPERATORS.map(([value, label]) => ({ value, label }));

const AGG_OPERATORS = [
  ['count', 'Count'], ['count_distinct', 'Count distinct'], ['sum', 'Sum'], ['avg', 'Average'],
  ['min', 'Minimum'], ['max', 'Maximum'], ['first', 'First value'], ['last', 'Last value']
];
const AGG_OP_ITEMS = AGG_OPERATORS.map(([value, label]) => ({ value, label }));
const AGG_OP_LABEL = Object.fromEntries(AGG_OPERATORS);

const FUNCTIONS_HELP = [
  ['round(x, digits)', 'Round a number. The number of digits is optional.'],
  ['abs(x)', 'Absolute value.'],
  ['int(x)', 'Cut decimals to make a whole number.'],
  ['float(x)', 'Convert to a decimal number.'],
  ['str(x)', 'Convert to text.'],
  ['upper(x)', 'UPPER CASE text.'],
  ['lower(x)', 'lower case text.'],
  ['trim(x)', 'Remove spaces at both ends.'],
  ['len(x)', 'Number of characters.'],
  ['concat(a, b, ...)', 'Join values as text.'],
  ['coalesce(a, b, ...)', 'First value that is not empty.'],
  ['ifelse(cond, yes, no)', 'Pick one value based on a condition.'],
  ['replace(x, old, new)', 'Replace part of a text.'],
  ['left(x, n)', 'First n characters.'],
  ['right(x, n)', 'Last n characters.']
];

const JOIN_TYPE_ITEMS = [
  { value: 'left', label: 'Left join (keep all left rows)' },
  { value: 'inner', label: 'Inner join (only matching rows)' },
  { value: 'right', label: 'Right join (keep all right rows)' },
  { value: 'full', label: 'Full join (keep all rows from both)' }
];
const JOIN_TYPE_LABEL = { left: 'Left join', inner: 'Inner join', right: 'Right join', full: 'Full join' };

const STEP_BASE_NAMES = {
  source: 'Load file', database: 'Load from database', api: 'Load from API', filter: 'Filter rows', select: 'Choose columns', rename: 'Rename columns', derive: 'Add column',
  sql: 'SQL query', sort: 'Sort rows', aggregate: 'Summarize', pivot: 'Pivot columns', unpivot: 'Unpivot columns', split: 'Split column', merge: 'Merge columns', date: 'Format dates', top_n: 'Top N rows', check: 'Check data', join: 'Join tables', union: 'Append rows', dedupe: 'Remove duplicates',
  export: 'Export CSV', db_export: 'Export to database', api_export: 'Send to API',
  date_math: 'Date math', regex_extract: 'Extract with regex', fill_empty: 'Fill empty values', rank: 'Rank rows', running_total: 'Running total', clean_text: 'Clean text', plugin: 'Plugin step'
};

const state = {
  project: null,
  path: '',
  projectDir: '',
  paths: {},
  resultMap: {},
  run: null,
  selectedId: null,
  dirty: false,
  savedSnapshot: '',
  runSeq: 0,
  previewTimer: null,
  previewPending: false,
  running: false,
  search: '',
  dbTables: {},
  previewLimit: PREVIEW_LIMIT,
  undoStack: [],
  redoStack: [],
  undoBase: '',
  lastEditAt: 0,
  stepClipboard: null,
  runParams: null,
  previewSort: null,
  cellSelection: null,
  previewView: null,
  draftTimer: null,
  runProgressTimer: null,
  stepSearch: '',
  selectedIds: new Set(),
  flowZoom: 1,
  compactFlow: false
};

let activeModal = null;
let lastModalFocus = null;
let secretsUI = null;
let fb = null;
let connUI = null;
let apiUI = null;
let sharedApis = null;
let sharedApiError = '';
let apiStepHelper = null;
let pendingInsertIndex = null;
let dragUI = null;
let historyUI = null;
let dashboardUI = null;
let helpUI = null;
let helpCache = null;
let sqlUI = null;
let catalogUI = null;

/* ---------------------------------------------------------------- Utilities */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}
function clone(value) { return JSON.parse(JSON.stringify(value)); }
function basename(path) { const parts = String(path || '').replace(/\\/g, '/').split('/'); return parts[parts.length - 1] || ''; }
function dirnamePath(path) {
  const raw = String(path || '').replace(/\\/g, '/');
  const index = raw.lastIndexOf('/');
  if (index < 0) return '';
  if (index === 0) return '/';
  const parent = raw.slice(0, index);
  if (/^[A-Za-z]:$/.test(parent)) return `${parent}/`;
  return parent;
}
function joinPath(dir, name) {
  if (!dir) return name;
  return `${String(dir).replace(/\/+$/, '')}/${String(name).replace(/^\/+/, '')}`;
}
function isAbsolutePath(path) { return /^([A-Za-z]:[\\/]|\/)/.test(String(path || '')); }
function formatInt(value) { return Number(value || 0).toLocaleString('en-US'); }
function formatDuration(ms) {
  const value = Number(ms || 0);
  return value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${Math.max(0, Math.round(value))} ms`;
}
function formatBytes(bytes) {
  if (bytes == null) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
function plural(count, one, many) { return `${formatInt(count)} ${Number(count) === 1 ? one : many}`; }
function slugify(text) {
  return String(text || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 48) || 'project';
}
function compactError(message) { return String(message || '').replace(/\s+/g, ' ').trim(); }

const GROUP_COLORS = { blue: '#3b82f6', teal: '#14b8a6', amber: '#f59e0b', purple: '#8b5cf6', slate: '#64748b' };
const DRAFT_KEY = 'pymorph:draft:v1';
function groupColor(color) {
  if (color && GROUP_COLORS[color]) return GROUP_COLORS[color];
  if (/^#[0-9a-fA-F]{3,8}$/.test(String(color || ''))) return color;
  return GROUP_COLORS.blue;
}
function genGroupId() {
  const used = new Set(((state.project && state.project.groups) || []).map((g) => g.id));
  let id;
  do { id = `group_${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-3)}`; } while (used.has(id));
  return id;
}
function ensureProjectMeta(project = state.project) {
  if (!project || typeof project !== 'object') return project;
  if (!Array.isArray(project.groups)) project.groups = [];
  if (!Array.isArray(project.notes)) project.notes = [];
  project.notes = project.notes.filter((note) => note && typeof note === 'object').map((note) => ({
    ...note,
    id: String(note.id || `note_${Math.random().toString(36).slice(2, 8)}`),
    text: String(note.text ?? '')
  }));
  if (!Array.isArray(project.steps)) project.steps = [];
  return project;
}
function normalizeGroups(project = state.project) {
  if (!project) return [];
  ensureProjectMeta(project);
  const ids = new Set((project.steps || []).map((step) => step.id));
  const seen = new Set();
  project.groups = project.groups.filter((g) => g && typeof g === 'object').map((g) => {
    const stepIds = (Array.isArray(g.step_ids) ? g.step_ids : []).filter((id) => ids.has(id) && !seen.has(id));
    stepIds.forEach((id) => seen.add(id));
    return {
      id: String(g.id || genGroupId()), name: String(g.name || 'Group').trim() || 'Group',
      color: groupColor(g.color), step_ids: stepIds, collapsed: !!g.collapsed
    };
  }).filter((g) => g.step_ids.length > 0);
  return project.groups;
}
function stepGroupFor(stepId, project = state.project) {
  if (!project || !Array.isArray(project.groups)) return null;
  return project.groups.find((g) => Array.isArray(g.step_ids) && g.step_ids.includes(stepId)) || null;
}
function readDraft() {
  try {
    const raw = window.localStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    const draft = JSON.parse(raw);
    if (!draft || typeof draft !== 'object' || !draft.project || typeof draft.project !== 'object') return null;
    return draft;
  } catch (error) { return null; }
}
function saveDraftNow() {
  if (!state.project) return;
  try {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ project: state.project, path: state.path || '', projectDir: state.projectDir || '', savedAt: new Date().toISOString() }));
  } catch (error) { /* storage can be full or disabled */ }
}
function scheduleDraftSave() {
  if (!state.project) return;
  if (state.draftTimer) clearTimeout(state.draftTimer);
  state.draftTimer = setTimeout(() => { state.draftTimer = null; saveDraftNow(); }, 700);
}
function clearDraft() {
  if (state.draftTimer) { clearTimeout(state.draftTimer); state.draftTimer = null; }
  try { window.localStorage.removeItem(DRAFT_KEY); } catch (error) { /* ignore */ }
  const banner = document.getElementById('draftBanner');
  if (banner) banner.hidden = true;
}
function checkDraftBanner() {
  const banner = document.getElementById('draftBanner');
  const draft = readDraft();
  if (!banner) return draft;
  if (!draft) { banner.hidden = true; return null; }
  let differs = true;
  try { differs = !state.project || JSON.stringify(draft.project) !== JSON.stringify(state.project); } catch (error) { differs = true; }
  if (!differs) { banner.hidden = true; return null; }
  const text = document.getElementById('draftBannerText');
  if (text) {
    const when = new Date(draft.savedAt);
    text.textContent = `Unsaved draft from ${Number.isNaN(when.getTime()) ? 'an earlier session' : when.toLocaleString()}`;
  }
  banner.hidden = false;
  return draft;
}
function restoreDraft() {
  const draft = readDraft();
  if (!draft || !draft.project) { discardDraft(); return; }
  state.project = draft.project;
  state.projectDir = draft.projectDir || state.projectDir;
  state.path = draft.path || state.path;
  ensureProjectMeta();
  normalizeGroups();
  state.undoStack = [];
  state.redoStack = [];
  state.undoBase = state.savedSnapshot || JSON.stringify(state.project);
  state.savedSnapshot = state.undoBase;
  state.lastEditAt = 0;
  state.dirty = false;
  state.selectedId = pickDefaultStep();
  const banner = document.getElementById('draftBanner');
  if (banner) banner.hidden = true;
  markDirty();
  renderAll();
  executeRun(false);
  toast('Draft restored.', 'success', 2600);
}
function discardDraft() {
  clearDraft();
  toast('Draft discarded.', 'info', 2000);
}

async function api(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    throw new Error('Cannot reach the local Python server. Is PyMorph Studio still running?');
  }
  const text = await response.text();
  let data = null;
  if (text) { try { data = JSON.parse(text); } catch (error) { data = null; } }
  if (!response.ok) throw new Error((data && data.error) || `Request failed (${response.status}).`);
  return data || {};
}
function postJson(url, body) {
  return api(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
}

function getSelectedStep() {
  if (!state.project || !state.selectedId) return null;
  return state.project.steps.find((step) => step.id === state.selectedId) || null;
}
function stepIndex(step) { return state.project.steps.indexOf(step); }
function metaFor(type) { return TYPE_META[type] || FALLBACK_META; }
function inputColumnsAt(index) {
  if (index <= 0) return [];
  const previous = state.project.steps[index - 1];
  const result = previous ? state.resultMap[previous.id] : null;
  return result && Array.isArray(result.columns) ? result.columns : [];
}
function columnsForStep(id) {
  const result = state.resultMap[id];
  return result && Array.isArray(result.columns) ? result.columns : [];
}
function uniqueStepName(base, ignoreId = null) {
  const used = new Set(state.project.steps.filter((step) => step.id !== ignoreId).map((step) => String(step.name || '').toLowerCase()));
  if (!used.has(String(base).toLowerCase())) return base;
  let counter = 2;
  while (used.has(`${base} ${counter}`.toLowerCase())) counter += 1;
  return `${base} ${counter}`;
}
function genStepId() {
  let id;
  do {
    id = `step_${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-4)}`;
  } while (state.project.steps.some((step) => step.id === id));
  return id;
}
function pickDefaultStep() {
  const steps = state.project.steps;
  for (let i = steps.length - 1; i >= 0; i -= 1) {
    if (steps[i].type !== 'export') return steps[i].id;
  }
  return steps.length ? steps[steps.length - 1].id : null;
}

/* ---------------------------------------------------------------- Toasts */

function toast(message, type = 'success', duration = 4200) {
  const root = $('#toastRoot');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  const iconName = type === 'success' ? 'check' : type === 'info' ? 'info' : 'alert';
  el.innerHTML = `<span class="toast-ico">${icon(iconName, 16)}</span><span class="toast-msg">${esc(message)}</span><button class="toast-x" type="button" aria-label="Dismiss">${icon('x', 14)}</button>`;
  root.appendChild(el);
  requestAnimationFrame(() => el.classList.add('show'));
  let removed = false;
  const remove = () => {
    if (removed) return;
    removed = true;
    el.classList.remove('show');
    setTimeout(() => el.remove(), 230);
  };
  el.querySelector('.toast-x').addEventListener('click', remove);
  setTimeout(remove, duration);
}

/* ---------------------------------------------------------------- State and rendering */

function adoptState(data, { selectDefault = true, keepDraft = false } = {}) {
  if (state.previewTimer) { clearTimeout(state.previewTimer); state.previewTimer = null; }
  state.runSeq += 1;
  state.running = false;
  state.previewPending = false;
  state.project = ensureProjectMeta(data.project);
  normalizeGroups();
  state.path = data.path || '';
  state.paths = data.paths || state.paths || {};
  state.projectDir = data.project_dir || state.paths.root || '';
  state.savedSnapshot = JSON.stringify(state.project);
  state.dirty = false;
  state.undoStack = [];
  state.redoStack = [];
  state.undoBase = state.savedSnapshot;
  state.lastEditAt = 0;
  state.search = '';
  state.stepSearch = '';
  state.previewSort = null;
  state.cellSelection = null;
  state.previewView = null;
  state.dbTables = {};
  state.runParams = null;
  state.selectedIds = new Set();
  connUI = null;
  apiUI = null;
  secretsUI = null;
  state.selectedId = selectDefault ? pickDefaultStep() : null;
  applyRun(data.results || { ok: true, results: [] });
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  const stepSearchEl = $('#stepSearch');
  if (stepSearchEl) stepSearchEl.value = '';
  if (!keepDraft) clearDraft();
  renderAll();
  if (keepDraft) checkDraftBanner();
  if (data.notice) toast(data.notice, 'info', 6500);
}

function applyRun(run) {
  state.run = run || { ok: true, results: [] };
  state.resultMap = {};
  state.cellSelection = null;
  (state.run.results || []).forEach((result) => { state.resultMap[result.id] = result; });
}

function markDirty() {
  if (!state.project) return;
  const now = JSON.stringify(state.project);
  if (now !== state.undoBase) {
    const idle = Date.now() - (state.lastEditAt || 0) > UNDO_IDLE_MS;
    if (idle && state.undoBase) {
      if (state.undoStack[state.undoStack.length - 1] !== state.undoBase) {
        state.undoStack.push(state.undoBase);
        if (state.undoStack.length > UNDO_LIMIT) state.undoStack.shift();
      }
      state.redoStack = [];
    }
    state.undoBase = now;
    state.lastEditAt = Date.now();
    updateUndoUI();
  }
  const dirty = now !== state.savedSnapshot;
  if (dirty !== state.dirty) {
    state.dirty = dirty;
    updateDirtyUI();
  }
  scheduleDraftSave();
}

function updateUndoUI() {
  const undoBtn = $('#undoBtn');
  const redoBtn = $('#redoBtn');
  if (undoBtn) {
    const canUndo = state.undoStack.length > 0;
    undoBtn.disabled = !canUndo;
    undoBtn.title = canUndo ? 'Undo (Ctrl+Z)' : 'Nothing to undo';
  }
  if (redoBtn) {
    const canRedo = state.redoStack.length > 0;
    redoBtn.disabled = !canRedo;
    redoBtn.title = canRedo ? 'Redo (Ctrl+Y)' : 'Nothing to redo';
  }
}

function restoreProjectSnapshot(snapshot) {
  state.project = JSON.parse(snapshot);
  if (state.selectedId && !state.project.steps.some((step) => step.id === state.selectedId)) state.selectedId = pickDefaultStep();
  state.search = '';
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  state.undoBase = snapshot;
  state.lastEditAt = 0;
  markDirty();
  renderAll();
  executeRun(false);
}

function undoProject() {
  if (!state.project || activeModal || !state.undoStack.length) return;
  const target = state.undoStack.pop();
  state.redoStack.push(JSON.stringify(state.project));
  if (state.redoStack.length > UNDO_LIMIT) state.redoStack.shift();
  restoreProjectSnapshot(target);
  updateUndoUI();
  toast('Undid the last change.', 'info', 1800);
}

function redoProject() {
  if (!state.project || activeModal || !state.redoStack.length) return;
  const target = state.redoStack.pop();
  state.undoStack.push(JSON.stringify(state.project));
  if (state.undoStack.length > UNDO_LIMIT) state.undoStack.shift();
  restoreProjectSnapshot(target);
  updateUndoUI();
  toast('Redid the change.', 'info', 1800);
}

function updateDirtyUI() {
  const project = state.project;
  if (!project) return;
  const saveBtn = $('#saveBtn');
  saveBtn.classList.toggle('has-changes', state.dirty);
  const dot = $('#savedDot');
  const text = $('#saveStateText');
  dot.classList.toggle('dirty', state.dirty);
  if (state.dirty) text.textContent = 'Unsaved changes';
  else if (state.path) text.textContent = 'All changes saved';
  else text.textContent = project.steps.length ? 'Not saved yet' : 'New project';
  document.title = `${state.dirty ? '• ' : ''}${project.name || 'Untitled project'} — PyMorph Studio`;
}

function renderAll() {
  renderTopbar();
  renderSidebar();
  renderFlow(false);
  renderInspector();
  renderPreview();
  updateRunState();
  updateDirtyUI();
  updateUndoUI();
  updateClipboardUI();
  enhanceAccessibility();
}

function accessibleFallbackName(id) {
  const text = String(id || '');
  let match = text.match(/^sortCol(\d+)$/);
  if (match) return `Sort column ${Number(match[1]) + 1}`;
  match = text.match(/^sortDir(\d+)$/);
  if (match) return `Sort direction ${Number(match[1]) + 1}`;
  match = text.match(/^aggCol(\d+)$/);
  if (match) return `Summary column ${Number(match[1]) + 1}`;
  match = text.match(/^aggOp(\d+)$/);
  if (match) return `Summary operation ${Number(match[1]) + 1}`;
  const words = text.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/([a-zA-Z])(\d+)/, '$1 $2').trim();
  if (!words) return '';
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function enhanceAccessibility(root = document) {
  root.querySelectorAll('button.icon-btn:not([aria-label])').forEach((btn) => {
    if (btn.title) btn.setAttribute('aria-label', btn.title);
  });
  root.querySelectorAll('.step-link, .flow-card').forEach((el) => {
    const selected = el.classList.contains('is-selected') || el.classList.contains('is-multiselected');
    el.setAttribute('aria-pressed', selected ? 'true' : 'false');
  });
  root.querySelectorAll('input:not([type="hidden"]), select, textarea').forEach((field) => {
    if (field.getAttribute('aria-label') || field.getAttribute('aria-labelledby') || field.getAttribute('title')) return;
    if (field.closest('label')) return;
    if (field.id) {
      const byFor = root.querySelector ? root.querySelector(`label[for="${field.id.replace(/"/g, '\\"')}"]`) : null;
      if (byFor) return;
    }
    const block = field.closest('.form-block');
    const blockLabel = block ? block.querySelector('.field-label') : null;
    const text = blockLabel ? blockLabel.textContent.trim().replace(/\s+/g, ' ') : '';
    const fallback = text || accessibleFallbackName(field.id);
    if (fallback) field.setAttribute('aria-label', fallback);
  });
}

function renderTopbar() {
  const project = state.project;
  if (!project) return;
  const nameInput = $('#projectNameInput');
  if (document.activeElement !== nameInput) nameInput.value = project.name || '';
  const pathText = $('#projectPathText');
  pathText.textContent = state.path || 'Not saved yet';
  pathText.title = state.path ? state.projectDir : 'This project has not been saved yet.';
  $('#projectStepSummary').textContent = plural(project.steps.length, 'step', 'steps');
  const connCount = Array.isArray(project.connections) ? project.connections.length : 0;
  const connBadge = $('#connectionsCount');
  if (connBadge) { connBadge.textContent = String(connCount); connBadge.hidden = connCount === 0; }
  const connBtn = $('#connectionsBtn');
  if (connBtn) connBtn.title = connCount ? `Database connections (${connCount} saved)` : 'Database connections';
  const apiCount = Array.isArray(project.api_connections) ? project.api_connections.length : 0;
  const apiBadge = $('#apisCount');
  if (apiBadge) { apiBadge.textContent = String(apiCount); apiBadge.hidden = apiCount === 0; }
  const apiBtn = $('#apisBtn');
  if (apiBtn) apiBtn.title = apiCount ? `API connections (${apiCount} saved)` : 'API connections';
}

function renderSidebar() {
  const project = state.project;
  if (!project) return;
  ensureProjectMeta();
  normalizeGroups();
  if (!(state.selectedIds instanceof Set)) state.selectedIds = new Set();
  for (const id of Array.from(state.selectedIds)) { if (!project.steps.some((step) => step.id === id)) state.selectedIds.delete(id); }
  const list = $('#stepList');
  const emptyEl = $('#stepSearchEmpty');
  $('#sidebarStepCount').textContent = String(project.steps.length);
  if (emptyEl) emptyEl.hidden = true;
  if (!project.steps.length) {
    list.innerHTML = '<div class="sidebar-empty">No steps yet.<br>Add a step to start shaping your data.</div>';
    return;
  }
  const query = String(state.stepSearch || '').trim().toLowerCase();
  const matchesQuery = (step, index) => !query || [step.name, step.type, metaFor(step.type).label, stepSummary(step, index)].join(' ').toLowerCase().includes(query);
  const stepHtml = (step, index, group) => {
    const meta = metaFor(step.type);
    const result = state.resultMap[step.id];
    const status = step.disabled || (result && result.status === 'disabled') ? 'off' : (!result ? 'idle' : result.status === 'ok' ? 'ok' : 'error');
    const selected = step.id === state.selectedId;
    const groupBar = group ? `border-left:3px solid ${esc(group.color || GROUP_COLORS.blue)};` : '';
    const multi = state.selectedIds.size > 1 && state.selectedIds.has(step.id);
    return `<button type="button" class="step-link ${selected ? 'is-selected' : ''} ${multi ? 'is-multiselected' : ''} ${step.disabled ? 'is-disabled' : ''}" draggable="true" data-action="select-step" data-id="${esc(step.id)}" style="${groupBar}" aria-pressed="${selected || multi ? 'true' : 'false'}" title="${esc(step.name || meta.label)} — drag to reorder; Ctrl+click to select more">
      <span class="step-index">${String(index + 1).padStart(2, '0')}</span>
      <span class="step-ico" style="color:${meta.color};background:${meta.bg}">${icon(meta.icon, 15)}</span>
      <span class="step-link-text"><span class="step-link-name">${esc(step.name || meta.label)}</span><span class="step-link-type">${esc(step.disabled ? 'Off · ' + meta.label : meta.label)}</span></span>
      <span class="step-status ${status}"></span>
    </button>`;
  };
  const indexOf = new Map(project.steps.map((step, index) => [step.id, index]));
  const renderedGroups = new Set();
  const html = [];
  project.steps.forEach((step, index) => {
    const group = stepGroupFor(step.id);
    if (group) {
      if (renderedGroups.has(group.id)) return;
      renderedGroups.add(group.id);
      const members = project.steps.map((item, i) => ({ item, i })).filter(({ item }) => group.step_ids.includes(item.id));
      const visibleMembers = members.filter(({ item, i }) => matchesQuery(item, i));
      const groupMatches = query && String(group.name || '').toLowerCase().includes(query);
      if (query && !groupMatches && !visibleMembers.length) return;
      const shownMembers = groupMatches && query ? members : visibleMembers;
      html.push(`<div class="step-group" data-group="${esc(group.id)}">
        <div class="step-group-head" style="--group-color:${esc(group.color || GROUP_COLORS.blue)}">
          <button type="button" class="group-toggle" data-action="toggle-group" data-id="${esc(group.id)}" title="${group.collapsed ? 'Expand group' : 'Collapse group'}" aria-label="${group.collapsed ? 'Expand group' : 'Collapse group'}">${icon(group.collapsed ? 'chevronRight' : 'arrowDown', 12)}</button>
          <span class="step-group-dot"></span><span class="step-group-name">${esc(group.name || 'Group')}</span><span class="step-group-count">${members.length}</span>
        </div>
        ${group.collapsed ? `<div class="step-group-hidden">${members.length} ${members.length === 1 ? 'step' : 'steps'} hidden</div>` : shownMembers.map(({ item, i }) => stepHtml(item, i, group)).join('')}
      </div>`);
      return;
    }
    if (matchesQuery(step, index)) html.push(stepHtml(step, index, null));
  });
  list.innerHTML = html.join('');
  if (query && !list.querySelector('.step-link') && emptyEl) emptyEl.hidden = false;
  const selected = list.querySelector('.step-link.is-selected');
  if (selected) selected.scrollIntoView({ block: 'nearest' });
}

function stepSummaryBase(step, index) {
  const config = step.config || {};
  const meta = metaFor(step.type);
  if (step.type === 'source') {
    const incremental = config.incremental_column ? ` · incremental on ${config.incremental_column}` : '';
    return (config.path ? basename(config.path) : 'Choose a data file') + incremental;
  }
  if (step.type === 'api') {
    const conn = apiConnectionById(config.connection);
    const connName = conn ? conn.name : 'choose a connection';
    const provider = conn ? (conn.provider || 'rest') : 'rest';
    if (provider === 'google_sheets') {
      const sheet = String(config.spreadsheet_id || '').trim();
      const range = String(config.range || '').trim();
      return `${connName} · ${sheet ? (range ? `${sheet} · ${range}` : sheet) : 'choose a sheet'}`;
    }
    if (provider === 'bigquery') return `${connName} · ${config.sql ? 'SQL query' : 'write a SQL query'}`;
    if (provider === 'airtable') return `${connName} · ${config.table ? `${config.base_id || 'Airtable'} · ${config.table}` : 'choose a table'}`;
    const method = String(config.method || 'GET').toUpperCase();
    const target = String(config.path || '').trim();
    return `${connName} · ${method}${target ? ` ${target}` : ''}`;
  }
  if (step.type === 'database') {
    const conn = dbConnectionById(config.connection);
    const connName = conn ? conn.name : 'choose a connection';
    const incremental = config.incremental_column ? ` · incremental on ${config.incremental_column}` : '';
    if ((config.mode || 'table') === 'table') {
      const tableName = config.table ? (config.schema ? `${config.schema}.${config.table}` : config.table) : 'pick a table';
      return `${connName} · ${tableName}${incremental}`;
    }
    return `${connName} · SQL query${incremental}`;
  }
  if (step.type === 'db_export') {
    const conn = dbConnectionById(config.connection);
    const connName = conn ? conn.name : 'choose a connection';
    const tableName = config.table ? (conn && (conn.kind === 'postgres' || conn.kind === 'duckdb' || conn.kind === 'sqlserver') && config.schema ? `${config.schema}.${config.table}` : config.table) : 'choose a table';
    const modeText = config.mode === 'upsert' ? 'Update or insert' : (config.mode === 'append' ? (config.skip_existing ? 'Append rows, skip existing' : 'Append rows') : 'Replace table');
    return `${connName} · ${tableName} · ${modeText}`;
  }
  if (step.type === 'api_export') {
    const conn = apiConnectionById(config.connection);
    const connName = conn ? conn.name : 'choose a connection';
    const provider = conn ? apiProvider(conn) : 'rest';
    if (provider === 'google_sheets') return `${connName} · Sheets ${config.write_mode === 'update' ? 'update' : 'append'} ${config.range || 'choose a range'}`;
    if (provider === 'bigquery') return `${connName} · BigQuery insert ${config.table || 'choose a table'}`;
    const method = String(config.method || 'POST').toUpperCase();
    const target = String(config.path || '').trim();
    return `${connName} · ${method}${target ? ` ${target}` : ''}`;
  }
  if (step.type === 'filter') {
    const conditions = Array.isArray(config.conditions) ? config.conditions : [];
    if (!conditions.length) return 'No conditions yet';
    const parts = conditions.slice(0, 2).map((cond) => {
      const op = cond.op || 'eq';
      if (op === 'is_empty' || op === 'not_empty') return `${cond.column || '?'} ${FILTER_OP_LABEL[op] || op}`;
      return `${cond.column || '?'} ${FILTER_OP_LABEL[op] || op} ${cond.value === '' || cond.value == null ? '""' : cond.value}`;
    });
    if (conditions.length > 2) parts.push(`+${conditions.length - 2} more`);
    return parts.join(config.match === 'any' ? ' or ' : ' and ');
  }
  if (step.type === 'select') {
    const columns = Array.isArray(config.columns) ? config.columns : [];
    return columns.length ? `Keeps ${plural(columns.length, 'column', 'columns')}` : 'No columns chosen';
  }
  if (step.type === 'rename') {
    const count = (Array.isArray(config.renames) ? config.renames : []).filter((item) => item && item.to && item.to !== item.from).length;
    return count ? `${plural(count, 'column', 'columns')} renamed` : 'No renames yet';
  }
  if (step.type === 'derive') {
    if (!config.column) return 'Set a column name';
    return `${config.column} = ${config.expression || '…'}`;
  }
  if (step.type === 'sql') {
    const query = String(config.query || '').replace(/\s+/g, ' ').trim();
    if (!query) return 'Enter a SQL query';
    return query.length > 46 ? `${query.slice(0, 46)}…` : query;
  }
  if (step.type === 'sort') {
    const keys = Array.isArray(config.keys) ? config.keys : [];
    if (!keys.length) return 'Choose a sort key';
    return keys.map((key) => `${key.column || '?'} ${key.direction === 'desc' ? '↓' : '↑'}`).join(', ');
  }
  if (step.type === 'aggregate') {
    const groups = Array.isArray(config.group_by) ? config.group_by : [];
    const aggs = Array.isArray(config.aggregations) ? config.aggregations : [];
    if (!aggs.length) return 'No summaries yet';
    const by = groups.length ? `by ${groups.slice(0, 2).join(', ')}${groups.length > 2 ? ' +' : ''}` : 'whole table';
    return `${by} · ${plural(aggs.length, 'summary', 'summaries')}`;
  }
  if (step.type === 'pivot') {
    if (!config.column) return 'Choose columns to pivot';
    return `Rows by ${config.column} → ${config.value_column || 'values'}`;
  }
  if (step.type === 'unpivot') {
    const cols = Array.isArray(config.value_columns) ? config.value_columns : [];
    return cols.length ? `Unpivot ${plural(cols.length, 'column', 'columns')}` : 'Choose columns to unpivot';
  }
  if (step.type === 'join') {
    const right = state.project.steps.slice(0, index).find((item) => item.id === config.right_step);
    return `${JOIN_TYPE_LABEL[config.how] || 'Join'} → ${right ? right.name : 'choose a step'}`;
  }
  if (step.type === 'union') {
    const other = state.project.steps.slice(0, index).find((item) => item.id === config.other_step);
    return `Append ${other ? other.name : 'an earlier step'}`;
  }
  if (step.type === 'dedupe') {
    const subset = Array.isArray(config.subset) ? config.subset : [];
    if (config.match === 'fuzzy') {
      return `Similar text ≥ ${config.threshold ?? 0.85} · ${config.keep === 'last' ? 'keep last' : 'keep first'}`;
    }
    return `${config.keep === 'last' ? 'Keep last' : 'Keep first'} · ${subset.length ? plural(subset.length, 'column', 'columns') : 'all columns'}`;
  }
  if (step.type === 'plugin') {
    return config.path ? `${basename(config.path)} · ${config.function || 'transform'}` : 'Choose a Python file';
  }
  if (step.type === 'split') {
    return config.column ? `Split ${config.column} by “${config.delimiter ?? ','}”` : 'Choose a column to split';
  }
  if (step.type === 'merge') {
    const cols = Array.isArray(config.columns) ? config.columns : [];
    return cols.length ? `Merge ${cols.slice(0, 3).join(', ')}${cols.length > 3 ? ' +' : ''} → ${config.target || '?'}` : 'Choose columns to merge';
  }
  if (step.type === 'date') {
    return config.column ? `${config.column} → ${config.output_format || 'yyyy-MM-dd'}` : 'Choose a date column';
  }
  if (step.type === 'top_n') {
    const rowCount = config.count === '' || config.count == null ? '?' : config.count;
    const groups = Array.isArray(config.group_by) ? config.group_by : [];
    const by = groups.length ? ` by ${groups.slice(0, 2).join(', ')}${groups.length > 2 ? ' +' : ''}` : '';
    return config.column ? `${config.direction === 'asc' ? 'Bottom' : 'Top'} ${rowCount} by ${config.column}${by}` : 'Choose a column to rank by';
  }
  if (step.type === 'check') {
    const rules = Array.isArray(config.checks) ? config.checks : [];
    return rules.length ? plural(rules.length, 'check', 'checks') : 'No checks yet';
  }
  if (step.type === 'date_math') {
    if (!config.column) return 'Choose a date column';
    if ((config.mode || 'shift') === 'diff') return `Days from ${config.other_column || '?'} to ${config.column}`;
    const amount = config.amount === '' || config.amount == null ? '?' : config.amount;
    return `${config.column} ${Number(amount) < 0 ? '−' : '+'} ${Math.abs(Number(amount) || 0)} ${config.unit || 'days'}`;
  }
  if (step.type === 'regex_extract') {
    if (!config.column) return 'Choose a text column';
    if (!config.pattern) return `Extract from ${config.column}`;
    return `${config.column} → ${config.target || `${config.column}_match`}`;
  }
  if (step.type === 'fill_empty') {
    const cols = Array.isArray(config.columns) ? config.columns : [];
    const target = cols.length ? `${cols.slice(0, 2).join(', ')}${cols.length > 2 ? ' +' : ''}` : 'all columns';
    const method = { value: 'a fixed value', column: 'another column', forward: 'the value above', backward: 'the value below' }[config.method || 'value'] || config.method;
    return `Fill empty in ${target} with ${method}`;
  }
  if (step.type === 'rank') {
    const label = { row_number: 'Row number', rank: 'Rank', dense_rank: 'Dense rank' }[config.mode || 'row_number'] || 'Rank';
    return config.column ? `${label} by ${config.column}` : label;
  }
  if (step.type === 'running_total') {
    return config.column ? `${config.column} → ${config.target || `${config.column}_running`}` : 'Choose a number column';
  }
  if (step.type === 'clean_text') {
    const cols = Array.isArray(config.columns) ? config.columns : [];
    return cols.length ? `Clean ${plural(cols.length, 'column', 'columns')}${config.case && config.case !== 'none' ? ` · ${config.case}` : ''}` : 'Clean all text columns';
  }
  if (step.type === 'export') {
    if (!config.path) return 'Choose a destination';
    return config.partition_by ? `${basename(config.path)}/ by ${config.partition_by}` : basename(config.path);
  }
  return meta.desc;
}

function stepSummary(step, index) {
  const text = stepSummaryBase(step, index);
  return step.disabled ? `Off · ${text}` : text;
}

function renderFlowNotes() {
  const project = state.project;
  const box = $('#flowNotes');
  if (!project || !box) return;
  ensureProjectMeta();
  const notes = project.notes || [];
  box.hidden = notes.length === 0;
  box.innerHTML = notes.map((note) => `<div class="flow-note" data-note-id="${esc(note.id)}">
    <textarea data-note-id="${esc(note.id)}" rows="2" placeholder="Write a note…" aria-label="Workflow note">${esc(note.text || '')}</textarea>
    <button type="button" class="icon-btn tiny subtle danger-hover" data-action="delete-note" data-id="${esc(note.id)}" title="Delete note" aria-label="Delete note">${icon('x', 13)}</button>
  </div>`).join('');
}

function renderFlow(scrollToSelected = false) {
  const project = state.project;
  if (!project) return;
  ensureProjectMeta();
  normalizeGroups();
  const steps = project.steps;
  const track = $('#flowTrack');
  $('#flowSubtitle').textContent = steps.length
    ? `${plural(steps.length, 'step', 'steps')} · click a step to preview it`
    : 'Add steps to build a data pipeline.';
  renderFlowNotes();
  if (!steps.length) {
    track.innerHTML = `<div class="flow-empty">
      <span class="flow-empty-icon">${icon('sparkles', 19)}</span>
      <span class="flow-empty-text"><strong>Your workflow starts here</strong><span>Load a file, then add steps to clean and shape the data.</span></span>
      <button type="button" class="btn btn-primary btn-sm" data-action="open-add">${icon('plus', 15)} Add first step</button>
    </div>`;
    updateFlowView();
    return;
  }
  const parts = [];
  const renderedGroups = new Set();
  steps.forEach((step, index) => {
    const group = stepGroupFor(step.id);
    if (group && group.collapsed) {
      if (!renderedGroups.has(group.id)) {
        renderedGroups.add(group.id);
        const members = steps.filter((item) => group.step_ids.includes(item.id));
        parts.push(`<button type="button" class="flow-card flow-group-summary" data-action="toggle-group" data-id="${esc(group.id)}" style="--group-color:${esc(group.color || GROUP_COLORS.blue)}" title="Expand group">
          <span class="flow-card-top"><span class="flow-group-dot" style="background:${esc(group.color || GROUP_COLORS.blue)}"></span><span class="flow-card-num">GROUP</span></span>
          <span class="flow-card-name">${esc(group.name || 'Group')}</span>
          <span class="flow-card-desc">${members.length} ${members.length === 1 ? 'step' : 'steps'} hidden</span>
          <span class="flow-card-foot"><span>Collapsed group</span><span>Expand</span></span>
        </button>`);
      }
      return;
    }
    if (group && !renderedGroups.has(group.id)) {
      renderedGroups.add(group.id);
      const members = steps.filter((item) => group.step_ids.includes(item.id));
      parts.push(`<div class="flow-group-head" style="--group-color:${esc(group.color || GROUP_COLORS.blue)}">
        <span class="flow-card-num">GROUP</span>
        <span class="flow-group-head-name">${esc(group.name || 'Group')}</span>
        <span class="flow-group-head-foot"><span>${members.length} ${members.length === 1 ? 'step' : 'steps'}</span><button type="button" class="group-toggle" data-action="toggle-group" data-id="${esc(group.id)}" title="Collapse group" aria-label="Collapse group">${icon('arrowUp', 12)}</button></span>
      </div>`);
    }
    const meta = metaFor(step.type);
    const result = state.resultMap[step.id];
    const off = !!step.disabled || (result && result.status === 'disabled');
    const status = off ? 'off' : (!result ? 'idle' : result.status === 'ok' ? 'ok' : 'error');
    const rowsText = off
      ? (result && result.status === 'disabled' ? `${plural(result.row_count, 'row', 'rows')} pass through` : 'Step is off')
      : result && result.status === 'ok' ? `${plural(result.row_count, 'row', 'rows')} × ${result.col_count}` : result ? 'Needs attention' : 'Not run yet';
    const summary = stepSummary(step, index);
    const groupStyle = group ? `--group-color:${esc(group.color || GROUP_COLORS.blue)};` : '';
    const multi = state.selectedIds.size > 1 && state.selectedIds.has(step.id);
    parts.push(`<button type="button" class="flow-card ${step.id === state.selectedId ? 'is-selected' : ''} ${multi ? 'is-multiselected' : ''} ${off ? 'is-disabled' : ''} ${group ? 'is-grouped' : ''}" draggable="true" data-action="select-step" data-id="${esc(step.id)}" aria-pressed="${step.id === state.selectedId || multi ? 'true' : 'false'}" style="--type-color:${meta.color};--type-bg:${meta.bg};${groupStyle}" title="${esc(summary)} — drag to reorder; Ctrl+click to select more">
      <span class="flow-card-top"><span class="flow-icon">${icon(meta.icon, 16)}</span><span class="flow-card-num">STEP ${String(index + 1).padStart(2, '0')}</span>${off ? '<span class="flow-group-badge" style="background:#64748b">Off</span>' : ''}${group ? `<span class="flow-group-badge" style="background:${esc(group.color || GROUP_COLORS.blue)}">${esc(group.name || 'Group')}</span>` : ''}<span class="flow-card-dot ${status}"></span></span>
      <span class="flow-card-name">${esc(step.name || meta.label)}</span>
      <span class="flow-card-desc">${esc(summary)}</span>
      <span class="flow-card-foot"><span class="flow-rows">${esc(rowsText)}</span><span>${esc(meta.label)}</span></span>
    </button>`);
    parts.push(`<div class="flow-link ${index === steps.length - 1 ? 'flow-link-end' : ''}"><button type="button" class="flow-add-btn" data-action="open-add" data-index="${index + 1}" title="Insert a step here" aria-label="Insert a step here">${icon('plus', 13)}</button></div>`);
  });
  track.innerHTML = parts.join('');
  updateFlowView();
  if (scrollToSelected) {
    const card = track.querySelector('.flow-card.is-selected');
    const scroller = $('#flowScroll');
    if (card && scroller) {
      const left = card.offsetLeft - (scroller.clientWidth - card.offsetWidth) / 2;
      scroller.scrollTo({ left: Math.max(0, left), behavior: 'smooth' });
    }
  }
}

function updateFlowView() {
  const track = $('#flowTrack');
  if (!track) return;
  const zoom = Math.max(0.5, Math.min(1.6, Number(state.flowZoom) || 1));
  state.flowZoom = zoom;
  track.classList.toggle('flow-compact', !!state.compactFlow);
  const scroller = $('#flowScroll');
  if (scroller) scroller.classList.toggle('is-compact', !!state.compactFlow);
  track.style.zoom = String(zoom);
  const value = $('#flowZoomValue');
  if (value) value.textContent = `${Math.round(zoom * 100)}%`;
  const count = $('#flowSelectionCount');
  const selectedCount = state.selectedIds instanceof Set ? state.selectedIds.size : 0;
  if (count) { count.hidden = selectedCount < 2; count.textContent = selectedCount > 1 ? `${selectedCount} selected` : ''; }
  const layoutBtn = $('#flowAutoLayoutBtn');
  if (layoutBtn) { layoutBtn.classList.toggle('is-active', !!state.compactFlow); layoutBtn.setAttribute('aria-pressed', state.compactFlow ? 'true' : 'false'); }
  const zoomEl = $('#flowZoomValue');
  if (zoomEl) zoomEl.setAttribute('aria-live', 'polite');
}

function setFlowZoom(zoom) {
  state.flowZoom = Math.max(0.5, Math.min(1.6, Math.round(Number(zoom) * 100) / 100 || 1));
  updateFlowView();
}

function fitFlowToScreen() {
  const track = $('#flowTrack');
  const scroller = $('#flowScroll');
  if (!track || !scroller) return;
  const previousZoom = state.flowZoom;
  const compact = state.compactFlow;
  track.style.zoom = '1';
  track.classList.remove('flow-compact');
  const width = track.scrollWidth || 1;
  const available = Math.max(200, scroller.clientWidth - 8);
  track.style.zoom = String(previousZoom);
  track.classList.toggle('flow-compact', compact);
  setFlowZoom(Math.min(1.15, Math.max(0.5, available / width)));
}

function toggleCompactFlow() {
  state.compactFlow = !state.compactFlow;
  try { localStorage.setItem('pymorph:flow-compact', state.compactFlow ? '1' : '0'); } catch (error) { /* ignore */ }
  updateFlowView();
}

function updateRunState() {
  const dot = $('#runStateDot');
  const text = $('#runStateText');
  const wrap = $('#runState');
  const run = state.run;
  wrap.classList.remove('error');
  dot.classList.remove('pending', 'error');
  if (state.previewPending) {
    dot.classList.add('pending');
    text.textContent = state.running ? 'Running workflow…' : 'Updating preview…';
    return;
  }
  if (!run || !run.results || !run.results.length) {
    text.textContent = 'No steps yet';
    dot.style.background = '#c4cad4';
    return;
  }
  dot.style.background = '';
  if (run.error_count > 0) {
    dot.classList.add('error');
    wrap.classList.add('error');
    text.textContent = `${run.error_count} ${run.error_count === 1 ? 'step needs' : 'steps need'} attention`;
    return;
  }
  text.textContent = `Live preview · ${formatDuration(run.duration_ms)}`;
}

function updateRunButton() {
  const button = $('#runBtn');
  button.disabled = state.running;
  const iconEl = $('#runBtnIcon');
  const label = $('#runBtnLabel');
  if (state.running) {
    iconEl.innerHTML = '<span class="spinner"></span>';
    iconEl.classList.add('ico');
    label.textContent = 'Running…';
  } else {
    iconEl.innerHTML = icon('play', 15);
    label.textContent = 'Run';
  }
}

/* ---------------------------------------------------------------- Preview */

function cellDisplay(value) {
  if (value === null) return { html: '<span class="null-pill">null</span>', numeric: false, text: 'null' };
  if (typeof value === 'number') return { html: esc(String(value)), numeric: true, text: String(value) };
  if (typeof value === 'boolean') return { html: value ? 'true' : 'false', numeric: false, text: value ? 'true' : 'false' };
  const text = String(value);
  if (text === '') return { html: '<span class="empty-mark">—</span>', numeric: false, text: '' };
  return { html: esc(text), numeric: false, text };
}

function renderPreview() {
  const body = $('#previewBody');
  const step = getSelectedStep();
  const iconEl = $('#previewIcon');
  const titleEl = $('#previewTitle');
  const subtitleEl = $('#previewSubtitle');
  const searchEl = $('#previewSearch');
  const copyBtn = $('#copyCellsBtn');
  const exportBtn = $('#exportPreviewBtn');
  const compareBtn = $('#compareStepBtn');
  const setTools = (copyDisabled, exportDisabled, compareDisabled) => {
    if (copyBtn) copyBtn.disabled = copyDisabled;
    if (exportBtn) exportBtn.disabled = exportDisabled;
    if (compareBtn) compareBtn.disabled = compareDisabled;
  };
  state.previewView = null;

  if (!step) {
    setTools(true, true, true);
    state.previewSort = null;
    state.cellSelection = null;
    subtitleEl.title = '';
    iconEl.innerHTML = icon('table', 17);
    iconEl.style.color = '';
    iconEl.style.background = '';
    titleEl.textContent = 'Data preview';
    subtitleEl.textContent = 'Select a step to see its data.';
    searchEl.disabled = true;
    searchEl.value = '';
    if (!state.project || !state.project.steps.length) {
      body.innerHTML = `<div class="state-pane">
        <span class="state-icon">${icon('sparkles', 23)}</span>
        <h3>Start with your data</h3>
        <p>Load a CSV, Excel, JSON, XML, Parquet, or TSV file, connect to a SQLite, DuckDB, or PostgreSQL database, or call a web API, then add steps to filter, calculate, join, and summarize. You can also open the example project to see how a workflow fits together.</p>
        <div class="state-actions">
          <button type="button" class="btn btn-primary" data-action="empty-load">${icon('upload', 15)} Load a data file</button>
          <button type="button" class="btn btn-secondary" data-action="load-demo">${icon('sparkles', 15)} Open example project</button>
        </div>
        <div class="state-note">You can also drop a data file anywhere in this window.</div>
      </div>`;
    } else {
      body.innerHTML = `<div class="state-pane"><span class="state-icon">${icon('table', 23)}</span><h3>Pick a step to preview it</h3><p>Select a card in the workflow to see its rows and settings.</p></div>`;
    }
    return;
  }

  const meta = metaFor(step.type);
  const index = stepIndex(step);
  const result = state.resultMap[step.id];
  iconEl.innerHTML = icon(meta.icon, 17);
  iconEl.style.color = meta.color;
  iconEl.style.background = meta.bg;

  if (!result) {
    titleEl.textContent = step.name || meta.label;
    subtitleEl.textContent = `Step ${index + 1} · ${meta.label}`;
    searchEl.disabled = true;
    setTools(true, true, (state.project.steps || []).length < 2);
    body.innerHTML = `<div class="loading-pane"><span class="big-spinner"></span><span>${state.previewPending ? 'Calculating preview…' : 'No preview yet'}</span></div>`;
    return;
  }

  titleEl.textContent = step.name || meta.label;
  if (result.status === 'error') {
    subtitleEl.textContent = `Step ${index + 1} · Needs attention`;
    subtitleEl.title = result.error || 'This step failed.';
    searchEl.disabled = true;
    searchEl.value = '';
    state.search = '';
    state.previewSort = null;
    state.cellSelection = null;
    setTools(true, true, true);
    const errorMessage = result.error || 'This step failed.';
    const failingRows = Array.isArray(result.error_rows) ? result.error_rows : [];
    const errColumns = Array.isArray(result.columns) ? result.columns : [];
    const errRowsData = Array.isArray(result.rows) ? result.rows : [];
    if (errColumns.length && errRowsData.length) {
      const failingSet = new Set(failingRows);
      const head = `<thead><tr><th class="row-num">#</th>${errColumns.map((column) => `<th>${esc(column)}</th>`).join('')}</tr></thead>`;
      const rowsHtml = errRowsData.map((row, i) => {
        const number = i + 1;
        const cells = row.map((value) => {
          const cell = cellDisplay(value);
          return `<td class="${cell.numeric ? 'num' : ''}">${cell.html}</td>`;
        }).join('');
        return `<tr class="${failingSet.has(number) ? 'is-failing' : ''}"><td class="row-num">${number}</td>${cells}</tr>`;
      }).join('');
      body.innerHTML = `<div class="preview-banner error">${icon('alert', 15)}<span><strong>${esc(errorMessage)}</strong>${failingRows.length ? `<br>Failing row(s): ${esc(failingRows.join(', '))}` : ''}</span></div>
        <div class="table-scroll"><table class="data-table">${head}<tbody>${rowsHtml}</tbody></table></div>
        <div class="table-footer"><span>Showing ${formatInt(errRowsData.length)} of ${plural(result.row_count || errRowsData.length, 'row', 'rows')}</span></div>`;
    } else {
      body.innerHTML = `<div class="state-pane">
        <span class="state-icon error">${icon('alert', 23)}</span>
        <h3>This step could not run</h3>
        <p class="error-message">${esc(errorMessage)}${failingRows.length ? `<br>Failing row(s): ${esc(failingRows.join(', '))}` : ''}</p>
        <p>Adjust the settings on the right. Upstream steps with errors also stop the steps below them.</p>
      </div>`;
    }
    return;
  }

  searchEl.disabled = false;
  const baseRows = Array.isArray(result.rows) ? result.rows : [];
  const totalRows = Number(result.row_count || 0);
  const columns = Array.isArray(result.columns) ? result.columns : [];
  let subtitle = `${plural(totalRows, 'row', 'rows')} × ${plural(columns.length, 'column', 'columns')}`;
  if (result.status === 'disabled') subtitle = `Step ${index + 1} · Off · ${plural(totalRows, 'row', 'rows')} × ${plural(columns.length, 'column', 'columns')}`;
  if (result.status !== 'disabled' && result.exported) {
    if (result.export_kind === 'database') subtitle += ` · written to table ${result.export_target}`;
    else if (result.export_kind === 'api') subtitle += ` · sent to ${result.export_target}`;
    else subtitle += ` · written to ${result.export_path}`;
  } else if (result.will_export) {
    if (result.export_kind === 'database') subtitle += ` · press Run to write table ${result.export_target}`;
    else if (result.export_kind === 'api') subtitle += ` · press Run to send to ${result.export_target}`;
    else subtitle += ' · ready to export';
  }
  subtitleEl.textContent = subtitle;
  subtitleEl.title = subtitle;

  const query = state.search.trim().toLowerCase();
  const indexed = baseRows.map((row, i) => ({ row, number: i + 1 }));
  const filtered = query ? indexed.filter((item) => item.row.some((value) => cellDisplay(value).text.toLowerCase().includes(query))) : indexed;
  if (state.previewSort && !columns.includes(state.previewSort.column)) state.previewSort = null;
  let displayed = filtered;
  if (state.previewSort) {
    const ci = columns.indexOf(state.previewSort.column);
    if (ci >= 0) displayed = filtered.slice().sort((a, b) => comparePreviewValues(a.row[ci], b.row[ci], state.previewSort.dir));
  }
  state.previewView = { columns, rows: displayed.map((item) => ({ row: item.row, number: item.number })) };
  setTools(!state.cellSelection, displayed.length === 0 || columns.length === 0, (state.project.steps || []).length < 2);

  let banner = '';
  if (result.status === 'disabled') {
    banner = `<div class="preview-banner disabled">${icon('info', 15)}<span>This step is turned off. Rows pass through unchanged.</span></div>`;
  } else if (result.exported) {
    const isDb = result.export_kind === 'database';
    const isApi = result.export_kind === 'api';
    banner = isApi
      ? `<div class="preview-banner success">${icon('check', 15)}<span>Sent ${plural(result.export_rows, 'row', 'rows')} to <strong>${esc(result.export_target || '')}</strong>.</span></div>`
      : `<div class="preview-banner success">${icon('check', 15)}<span>Wrote ${plural(result.export_rows, 'row', 'rows')} to ${isDb ? 'table ' : ''}<strong>${esc(isDb ? (result.export_target || '') : (result.export_path || ''))}</strong>.</span></div>`;
  } else if (Array.isArray(result.warnings) && result.warnings.length) {
    banner = `<div class="preview-banner warn">${icon('info', 15)}<span>${esc(result.warnings[0])}</span></div>`;
  }

  const tableHead = `<thead><tr><th class="row-num">#</th>${columns.map((column) => {
    const active = state.previewSort && state.previewSort.column === column;
    const arrow = active ? `<span class="sort-arrow">${state.previewSort.dir === 'asc' ? '▲' : '▼'}</span>` : '';
    return `<th class="sortable" data-action="sort-preview" data-col="${esc(column)}" title="Click to sort by ${esc(column)}">${esc(column)}${arrow}</th>`;
  }).join('')}</tr></thead>`;
  let tbody;
  if (!displayed.length) {
    const message = query ? `No preview rows match “${esc(state.search.trim())}”.` : 'No rows at this step.';
    tbody = `<tbody><tr><td class="empty-row" colspan="${columns.length + 1}">${message}</td></tr></tbody>`;
  } else {
    tbody = `<tbody>${displayed.map(({ row, number }) => `<tr><td class="row-num">${number}</td>${row.map((value, colIndex) => {
      const cell = cellDisplay(value);
      return `<td class="cell-select ${cell.numeric ? 'num' : ''}" data-action="select-cell" data-row="${number}" data-col="${colIndex}" title="${esc(cell.text)}">${cell.html}</td>`;
    }).join('')}</tr>`).join('')}</tbody>`;
  }

  let footerLeft;
  if (query) footerLeft = `Showing ${formatInt(displayed.length)} of ${plural(baseRows.length, 'preview row', 'preview rows')}${totalRows > baseRows.length ? ` (${formatInt(totalRows)} total)` : ''}`;
  else if (totalRows > baseRows.length) footerLeft = `Showing the first ${formatInt(baseRows.length)} of ${plural(totalRows, 'row', 'rows')}`;
  else footerLeft = `Showing all ${plural(totalRows, 'row', 'rows')}`;
  let footerRight = '';
  if (totalRows > PREVIEW_LIMIT) {
    const chips = PREVIEW_LIMIT_OPTIONS.map((limit) => `<button type="button" class="limit-chip ${state.previewLimit === limit ? 'is-active' : ''}" data-action="set-preview-limit" data-limit="${limit}" title="Show up to ${formatInt(limit)} preview rows">${formatInt(limit)}</button>`).join('');
    footerRight = `<span class="preview-limit-group"><span class="limit-label">Preview rows</span>${chips}</span>${totalRows > baseRows.length ? '<span class="limit-hint">Run or export uses every row.</span>' : ''}`;
  }

  const stats = Array.isArray(result.column_stats) ? result.column_stats : [];
  let summaryHtml = '';
  if (stats.length) {
    const statRows = stats.map((item) => `<tr><td title="${esc(item.name)}">${esc(item.name)}</td><td>${esc(item.type || '')}</td><td class="num">${formatInt(item.empty || 0)}</td><td class="num">${formatInt(item.distinct || 0)}</td><td>${esc(item.min == null ? '' : String(item.min))}</td><td>${esc(item.max == null ? '' : String(item.max))}</td></tr>`).join('');
    summaryHtml = `<details class="col-summary"><summary>${icon('table', 14)}<span>Column summary</span><span class="summary-count">${stats.length}</span></summary><div class="summary-scroll"><table class="summary-table"><thead><tr><th>Column</th><th>Type</th><th class="num">Empty</th><th class="num">Distinct</th><th>Minimum</th><th>Maximum</th></tr></thead><tbody>${statRows}</tbody></table></div></details>`;
  }

  body.innerHTML = `${banner}<div class="table-scroll"><table class="data-table">${tableHead}${tbody}</table></div>
    <div class="table-footer"><span>${esc(footerLeft)}</span><span class="footer-right">${footerRight}</span></div>${summaryHtml}`;
  updateCellSelectionUI();
}

/* ---------------------------------------------------------------- Inspector helpers */

function on(id, event, handler) {
  const el = document.getElementById(id);
  if (el) el.addEventListener(event, handler);
}

function optionsHtml(items, selected) {
  const selectedText = String(selected ?? '');
  return items.map((item) => {
    const value = String(item.value);
    return `<option value="${esc(value)}" ${value === selectedText ? 'selected' : ''}>${esc(item.label)}</option>`;
  }).join('');
}

function selectHtml(id, items, selected, cls = 'select') {
  return `<select id="${id}" class="${cls}">${optionsHtml(items, selected)}</select>`;
}

function columnSelectHtml(id, columns, selected, { allowStar = false, placeholder = 'Select a column…' } = {}) {
  const value = selected == null ? '' : String(selected);
  const items = [];
  if (placeholder !== null) items.push({ value: '', label: placeholder });
  if (allowStar) items.push({ value: '*', label: 'All rows (*)' });
  columns.forEach((column) => items.push({ value: column, label: column }));
  if (!items.some((item) => item.value === value)) items.push({ value, label: `${value || '(empty)'} (not available)` });
  return selectHtml(id, items, value);
}

function callout(html, kind = 'info', iconName = 'info') {
  return `<div class="callout ${kind}">${icon(iconName, 15)}<span>${html}</span></div>`;
}

function fieldHtml(label, controlHtml, hint) {
  return `<div class="form-block"><label class="field-label">${esc(label)}</label>${controlHtml}${hint ? `<p class="field-hint">${hint}</p>` : ''}</div>`;
}

function filterValuePlaceholder(op) {
  if (op === 'in' || op === 'not_in') return 'Separate values with commas';
  if (['gt', 'gte', 'lt', 'lte'].includes(op)) return 'Number or text';
  if (op === 'contains' || op === 'not_contains') return 'Text to find';
  return 'Value to match';
}

function aggDefaultName(column, op) {
  if (op === 'count' && (column === '*' || !column)) return 'row_count';
  return `${column || 'column'}_${op || 'sum'}`;
}

function updateInspectorStatus() {
  const el = $('#inspectorStatus');
  const step = getSelectedStep();
  if (!el) return;
  if (!step) { el.innerHTML = ''; return; }
  const result = state.resultMap[step.id];
  if (!result) {
    el.innerHTML = state.previewPending
      ? `<div class="insp-status neutral"><span class="mini-spinner"></span><span>Running preview…</span></div>`
      : `<div class="insp-status neutral"><span>No preview yet.</span></div>`;
    return;
  }
  if (result.status === 'disabled') {
    el.innerHTML = `<div class="insp-status off">${icon('info', 14)}<span>Step is off. Rows pass through unchanged.</span></div>`;
    return;
  }
  if (result.status === 'error') {
    el.innerHTML = `<div class="insp-status error">${icon('alert', 15)}<span>${esc(result.error || 'This step failed.')}</span></div>`;
    return;
  }
  el.innerHTML = `<div class="insp-status ok">${icon('check', 14)}<span>${plural(result.row_count, 'row', 'rows')} × ${plural(result.col_count, 'column', 'columns')} · ${formatDuration(result.duration_ms)}</span></div>`;
}

/* ---------------------------------------------------------------- Inspector shell */

function renderInspector() {
  const step = getSelectedStep();
  if (!step) { renderProjectInspector(); return; }
  if (state.selectedIds instanceof Set && state.selectedIds.size > 1) { renderMultiSelectInspector(); return; }
  const index = stepIndex(step);
  const meta = metaFor(step.type);
  const head = $('#inspectorHead');
  const scroll = $('#inspectorScroll');
  const canUp = index > 0;
  const canDown = index < state.project.steps.length - 1;
  head.innerHTML = `<div class="insp-head">
    <div class="insp-title-row">
      <span class="insp-type-badge" style="color:${meta.color};background:${meta.bg}">${icon(meta.icon, 18)}</span>
      <div class="insp-title-text"><div class="eyebrow">${esc(meta.group)} · STEP ${index + 1}</div><h2>${esc(meta.addTitle)}</h2></div>
    </div>
    <div class="insp-tools">
      <button type="button" class="step-enabled-toggle ${step.disabled ? 'is-off' : ''}" id="stepEnabledToggle" data-action="toggle-step-enabled" title="${step.disabled ? 'Step is off — click to turn it on' : 'Turn this step off to skip it during preview and run'}" aria-label="Turn this step on or off"><span id="stepEnabledLabel">${step.disabled ? 'Step is off' : 'Step is on'}</span></button>
      ${step.type === 'database' ? `<button type="button" class="icon-btn" data-action="refresh-db" title="Refresh data from the database">${icon('refresh', 16)}</button>` : ''}
      <button type="button" class="icon-btn" data-action="move-step" data-dir="-1" title="Move step up" ${canUp ? '' : 'disabled'}>${icon('arrowUp', 16)}</button>
      <button type="button" class="icon-btn" data-action="move-step" data-dir="1" title="Move step down" ${canDown ? '' : 'disabled'}>${icon('arrowDown', 16)}</button>
      <button type="button" class="icon-btn" data-action="copy-step" title="Copy step (Ctrl+C)">${icon('clipboard', 16)}</button>
      <button type="button" class="icon-btn" id="duplicateStepBtn" data-action="duplicate-step" title="Duplicate step" aria-label="Duplicate step">${icon('copy', 16)}</button>
      <button type="button" class="icon-btn danger-hover" data-action="delete-step" title="Delete step">${icon('trash', 16)}</button>
    </div>
  </div>`;
  let fieldsHtml = '';
  const renderer = STEP_RENDERERS[step.type];
  if (renderer) {
    try { fieldsHtml = renderer.render(step, index); }
    catch (error) { fieldsHtml = callout(`Could not build the settings form: ${esc(error.message)}`, 'warn', 'alert'); }
  } else {
    fieldsHtml = callout(`This step type (“${esc(step.type)}”) is not supported by this version of PyMorph Studio. You can delete the step or move it to another project.`, 'warn', 'alert');
  }
  scroll.innerHTML = `<div class="form-block"><label class="field-label" for="stepNameInput">Step name</label><input id="stepNameInput" class="text-input" value="${esc(step.name || '')}" maxlength="120" placeholder="${esc(meta.label)}" autocomplete="off" spellcheck="false"></div>${fieldsHtml}`;
  on('stepNameInput', 'input', (event) => {
    step.name = event.target.value;
    markDirty();
    renderSidebar();
    renderFlow(false);
    schedulePreview(450);
  });
  if (renderer) {
    try { renderer.bind(step, index); }
    catch (error) { toast(`Could not connect the form controls: ${error.message}`, 'error'); }
  }
  updateInspectorStatus();
  scroll.scrollTop = 0;
  enhanceAccessibility();
}

function renderProjectInspector() {
  const project = state.project;
  const head = $('#inspectorHead');
  const scroll = $('#inspectorScroll');
  if (!project) { head.innerHTML = ''; scroll.innerHTML = ''; return; }
  ensureProjectMeta();
  normalizeGroups();
  const typeCount = new Set(project.steps.map((step) => step.type)).size;
  const params = Array.isArray(project.params) ? project.params : [];
  const groups = project.groups || [];
  head.innerHTML = `<div class="insp-head">
    <div class="insp-title-row">
      <span class="insp-type-badge">${icon('sparkles', 18)}</span>
      <div class="insp-title-text"><div class="eyebrow">PROJECT</div><h2>Project overview</h2></div>
    </div>
  </div>`;
  scroll.innerHTML = `
    <div class="form-block">
      <label class="field-label" for="projectDescription">Notes</label>
      <textarea id="projectDescription" class="textarea" rows="4" placeholder="What does this workflow do?">${esc(project.description || '')}</textarea>
      <p class="field-hint">Notes stay with the steps in the project file.</p>
    </div>
    <div class="form-block">
      <div class="form-section-row"><span class="form-section-title">What's inside</span></div>
      <div class="overview-grid">
        <div class="overview-card"><div class="overview-num">${formatInt(project.steps.length)}</div><div class="overview-label">Workflow steps</div></div>
        <div class="overview-card"><div class="overview-num">${formatInt(typeCount)}</div><div class="overview-label">Step types in use</div></div>
      </div>
    </div>
    <div class="form-block">
      <div class="form-section-row"><span class="form-section-title">Project parameters</span><span class="count-badge">${params.length}</span></div>
      <p class="field-hint" style="margin:0 0 8px">Use <code>${'${name}'}</code> in paths, SQL, filters, API paths, and other step text. Give a parameter a default value to run without typing it every time.</p>
      ${params.length ? `<div class="param-list">${params.map((item, i) => `<div class="param-card">
        <div class="param-card-head"><input class="text-input param-name-input" data-param-index="${i}" data-field="name" value="${esc(item.name || '')}" placeholder="name" aria-label="Parameter name" autocomplete="off" spellcheck="false"><button type="button" class="icon-btn danger-hover" data-action="remove-param" data-index="${i}" title="Remove parameter" aria-label="Remove parameter">${icon('trash', 15)}</button></div>
        <input class="text-input param-default-input" data-param-index="${i}" data-field="default" value="${esc(item.default ?? '')}" placeholder="Default value (optional)" aria-label="Default value" autocomplete="off" spellcheck="false">
        <input class="text-input param-desc-input" data-param-index="${i}" data-field="description" value="${esc(item.description || '')}" placeholder="Description (optional)" aria-label="Description" autocomplete="off" spellcheck="false">
      </div>`).join('')}</div>` : ''}
      <button type="button" class="btn btn-secondary btn-block" data-action="add-param">${icon('plus', 15)} Add parameter</button>
    </div>
    <div class="form-block">
      <div class="form-section-row"><span class="form-section-title">Database connections</span><span class="count-badge">${(project.connections || []).length}</span></div>
      ${(project.connections || []).length
        ? `<div class="conn-mini-list">${project.connections.map((conn) => `<div class="conn-mini"><span class="conn-mini-ico ${esc(conn.kind)}">${icon('database', 14)}</span><span class="conn-mini-text"><strong>${esc(conn.name)}</strong><span>${esc(dbConnectionDetail(conn))}</span></span></div>`).join('')}</div>`
        : `<p class="field-hint" style="margin:0 0 8px">No database connections saved yet. Add one to load from or export to SQLite, DuckDB, or PostgreSQL.</p>`}
      <button type="button" class="btn btn-secondary btn-block" data-action="manage-connections">${icon('database', 15)} Manage database connections</button>
    </div>
    <div class="form-block">
      <div class="form-section-row"><span class="form-section-title">API connections</span><span class="count-badge">${(project.api_connections || []).length}</span></div>
      ${(project.api_connections || []).length
        ? `<div class="conn-mini-list">${project.api_connections.map((conn) => `<div class="conn-mini"><span class="conn-mini-ico api">${icon('api', 14)}</span><span class="conn-mini-text"><strong>${esc(conn.name)}</strong><span>${esc(apiConnectionDetail(conn))}</span></span></div>`).join('')}</div>`
        : `<p class="field-hint" style="margin:0 0 8px">No API connections saved yet. Add one to call a web API and read JSON, XML, or CSV.</p>`}
      <button type="button" class="btn btn-secondary btn-block" data-action="manage-apis">${icon('api', 15)} Manage API connections</button>
    </div>
    <div class="form-block" id="workflowGroupsSection">
      <div class="form-section-row"><span class="form-section-title">Workflow groups</span><span class="count-badge">${groups.length}</span></div>
      ${groups.length
        ? groups.map((group) => `<div class="group-mini"><span class="step-group-dot" style="background:${esc(group.color || GROUP_COLORS.blue)}"></span><span class="group-mini-name">${esc(group.name || 'Group')}</span><span class="group-mini-count">${plural(group.step_ids.length, 'step', 'steps')}</span><button type="button" class="btn btn-secondary btn-sm" data-action="toggle-group" data-id="${esc(group.id)}">${group.collapsed ? 'Expand' : 'Collapse'}</button><button type="button" class="icon-btn danger-hover" data-action="delete-group" data-id="${esc(group.id)}" title="Delete group" aria-label="Delete group">${icon('trash', 14)}</button></div>`).join('')
        : '<p class="field-hint" style="margin:0 0 8px">No groups yet. Group steps to label and fold parts of the flow.</p>'}
      <button type="button" class="btn btn-secondary btn-block" id="addGroupBtn" data-action="add-group">${icon('plus', 15)} Add group</button>
    </div>
    <div class="form-block" id="shareSection">
      <div class="form-section-row"><span class="form-section-title">Share and document</span></div>
      <p class="field-hint" style="margin:0 0 8px">Bundle the project with its data files for another computer. Secrets and <code>.env</code> files are left out. Export a readable workflow guide for review or handover.</p>
      <button type="button" class="btn btn-secondary btn-block" id="exportBundleBtn" data-action="bundle-export">${icon('package', 15)} Export project bundle</button>
      <button type="button" class="btn btn-secondary btn-block" id="importBundleBtn" data-action="bundle-import">${icon('upload', 15)} Import project bundle</button>
      <button type="button" class="btn btn-secondary btn-block" id="exportWorkflowDocsBtn" data-action="workflow-docs-export">${icon('fileText', 15)} Export workflow guide</button>
    </div>
    <div class="form-block" id="backupsSection">
      <div class="form-section-row"><span class="form-section-title">Backups</span></div>
      <div id="backupsList"><p class="field-hint">Loading backups…</p></div>
    </div>
    <div class="form-block">
      <div class="form-section-row"><span class="form-section-title">Quick tips</span></div>
      <ul class="tips-list">
        <li>Select any step in the workflow to preview its rows and edit its settings.</li>
        <li>Changes preview automatically. Press <strong>Run</strong> to write export files, change database tables, and send POST, PUT, PATCH, or DELETE API requests.</li>
        <li>Projects are stored as readable <code>.pymorph</code> JSON files in your chosen folder.</li>
      </ul>
    </div>
    <button type="button" class="btn btn-primary btn-block" data-action="open-add">${icon('plus', 15)} ${project.steps.length ? 'Add a step' : 'Add your first step'}</button>`;
  on('projectDescription', 'input', (event) => {
    state.project.description = event.target.value;
    markDirty();
  });
  updateInspectorStatus();
  loadBackups();
  enhanceAccessibility();
}

/* ---------------------------------------------------------------- Step field renderers */

const STEP_RENDERERS = {};

function incrementalFieldsHtml(config) {
  const enabled = !!String(config.incremental_column || '').trim();
  let html = `<div class="form-section-row" style="margin-top:14px"><span class="form-section-title">Incremental load</span><span class="count-badge" id="incrementalBadge">${enabled ? 'On' : 'Off'}</span></div>`;
  html += fieldHtml('Watermark column', `<input id="incColumn" class="text-input" value="${esc(config.incremental_column || '')}" placeholder="updated_at or id" autocomplete="off" spellcheck="false">`, 'Optional. On Run, keep only rows with a value newer than the last saved value in this column. Leave blank to load every row.');
  html += fieldHtml('First value', `<input id="incInitial" class="text-input" value="${esc(config.incremental_initial ?? '')}" placeholder="Load all rows the first time" autocomplete="off" spellcheck="false">`, 'Optional starting point for the first run, such as <code>2026-01-01</code> or <code>1000</code>.');
  html += `<div class="form-tip">${icon('info', 15)}<span>The newest value is saved in <code>.pymorph_state.json</code> in the project folder after a Run succeeds. Preview uses the saved value but never changes it. Rows with an empty watermark value are skipped.</span></div>`;
  return html;
}

function bindIncrementalFields(config) {
  on('incColumn', 'input', (event) => {
    config.incremental_column = event.target.value;
    const badge = document.getElementById('incrementalBadge');
    if (badge) badge.textContent = String(event.target.value || '').trim() ? 'On' : 'Off';
    markDirty();
    renderFlow(false);
    schedulePreview(420);
  });
  on('incInitial', 'input', (event) => {
    config.incremental_initial = event.target.value;
    markDirty();
    schedulePreview(420);
  });
}

/* --- Load file --- */
STEP_RENDERERS.source = {
  render(step) {
    const config = step.config;
    const format = config.format || 'auto';
    const lowerPath = String(config.path || '').toLowerCase();
    const showDelimiter = ['auto', 'csv'].includes(format);
    const showEncoding = ['auto', 'csv', 'tsv', 'json'].includes(format);
    const showSheet = ['auto', 'xlsx'].includes(format);
    const showJson = format === 'json' || (format === 'auto' && lowerPath.endsWith('.json'));
    const showXml = format === 'xml' || (format === 'auto' && lowerPath.endsWith('.xml'));
    const showParquet = format === 'parquet' || (format === 'auto' && lowerPath.endsWith('.parquet'));
    let html = fieldHtml('Data file', `<div class="input-group"><input id="srcPath" class="text-input" value="${esc(config.path || '')}" placeholder="Choose a CSV, TSV, JSON, XML, Parquet, or Excel file…" autocomplete="off" spellcheck="false"><button type="button" class="btn btn-secondary btn-compact" id="srcBrowse">${icon('folder', 15)} Browse</button></div>`, 'Use a path relative to the project folder, or pick any file on this computer.');
    html += fieldHtml('File format', selectHtml('srcFormat', [
      { value: 'auto', label: 'Detect from file name' }, { value: 'csv', label: 'CSV (comma-separated)' }, { value: 'tsv', label: 'TSV (tab-separated)' },
      { value: 'json', label: 'JSON records' }, { value: 'xml', label: 'XML rows' }, { value: 'parquet', label: 'Parquet file (.parquet)' }, { value: 'xlsx', label: 'Excel workbook (.xlsx)' }
    ], format));
    if (showDelimiter) {
      html += fieldHtml('Delimiter', selectHtml('srcDelimiter', [
        { value: ',', label: 'Comma ( , )' }, { value: ';', label: 'Semicolon ( ; )' }, { value: '\t', label: 'Tab' }, { value: '|', label: 'Pipe ( | )' }
      ], config.delimiter ?? ','), format === 'auto' ? 'Used for .csv and .txt files.' : '');
    }
    if (showEncoding) {
      html += fieldHtml('Text encoding', selectHtml('srcEncoding', [
        { value: '', label: 'Detect automatically' }, { value: 'utf-8', label: 'UTF-8' }, { value: 'cp1252', label: 'Windows-1252' }, { value: 'latin-1', label: 'Latin-1' }
      ], config.encoding ?? ''), 'Automatic works for most files.');
    }
    if (showSheet) {
      html += fieldHtml('Excel sheet', `<input id="srcSheet" class="text-input" value="${esc(config.sheet || '')}" placeholder="First sheet" autocomplete="off" spellcheck="false">`, 'Leave blank to read the first sheet.');
    }
    if (showJson) {
      html += fieldHtml('Records path', `<input id="srcRecordPath" class="text-input" value="${esc(config.record_path || '')}" placeholder="data.items" autocomplete="off" spellcheck="false">`, 'Optional JSON path with dots or indexes, such as <code>data.items</code> or <code>data.items[0].rows</code>. Leave blank to use the root or a single list value.');
      html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="srcFlatten" class="chk" ${config.flatten === true ? 'checked' : ''}><span>Flatten nested objects into dotted columns</span></label><p class="field-hint">Lists stay as compact JSON text. When this is off, nested objects also stay as JSON text.</p></div>`;
    }
    if (showXml) {
      html += fieldHtml('Row element path', `<input id="srcRowPath" class="text-input" value="${esc(config.row_path || '')}" placeholder="orders/order" autocomplete="off" spellcheck="false">`, 'Optional slash path, such as <code>orders/order</code> or <code>//order</code>. Leave blank to use the first repeated element. Attributes become <code>@name</code>; nested elements become dotted columns.');
    }
    if (showParquet) {
      const columnsText = Array.isArray(config.columns) ? config.columns.join(', ') : (config.columns || '');
      html += fieldHtml('Columns to read', `<input id="srcColumns" class="text-input" value="${esc(columnsText)}" placeholder="All columns" autocomplete="off" spellcheck="false">`, 'Optional. Type column names separated by commas, for example <code>id, region</code>. Parquet reads only these columns.');
      html += fieldHtml('Row limit', `<input id="srcLimit" class="text-input" type="number" min="1" step="1" value="${esc(config.limit ?? '')}" placeholder="All rows" autocomplete="off">`, 'Optional. Keep only the first rows of this source. Leave blank to read every row.');
      html += `<button type="button" class="btn btn-secondary btn-block" id="srcFolderBrowse">${icon('folder', 15)} Choose a Parquet folder</button>`;
      html += `<div style="margin-top:10px">${callout('The path can be one Parquet file or a folder of Parquet files. Folder names like <code>region=West</code> become columns. Preview reads at most 20,000 rows from Parquet sources and stops DuckDB sources at 20,000 rows. Run uses every row.', 'info')}</div>`;
    }
    html += incrementalFieldsHtml(config);
    html += `<div class="form-tip">${icon('sparkles', 15)}<span>Numbers are detected automatically. Codes that start with zero, such as 00417, stay as text.</span></div>`;
    return html;
  },
  bind(step) {
    const config = step.config;
    on('srcPath', 'change', (event) => {
      config.path = event.target.value.trim();
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(30);
    });
    on('srcBrowse', 'click', () => browseForSource(step));
    on('srcFormat', 'change', (event) => {
      config.format = event.target.value;
      if (config.format === 'json' && config.flatten === undefined) config.flatten = true;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('srcDelimiter', 'change', (event) => {
      config.delimiter = event.target.value;
      markDirty();
      schedulePreview(70);
    });
    on('srcEncoding', 'change', (event) => {
      config.encoding = event.target.value;
      markDirty();
      schedulePreview(70);
    });
    on('srcSheet', 'input', (event) => {
      config.sheet = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    on('srcRecordPath', 'input', (event) => {
      config.record_path = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    on('srcFlatten', 'change', (event) => {
      config.flatten = event.target.checked;
      markDirty();
      schedulePreview(70);
    });
    on('srcRowPath', 'input', (event) => {
      config.row_path = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    on('srcColumns', 'input', (event) => {
      config.columns = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    on('srcLimit', 'input', (event) => {
      config.limit = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    on('srcFolderBrowse', 'click', () => browseForSourceFolder(step));
    bindIncrementalFields(config);
  }
};

async function browseForSourceFolder(step) {
  const picked = await openFileBrowser({
    mode: 'dir', title: 'Choose a Parquet folder', exts: [],
    startDir: browserStartDir(step.config.path, state.projectDir),
    baseDir: state.path ? state.projectDir : null
  });
  if (!picked) return;
  const target = state.project.steps.find((item) => item.id === step.id);
  if (!target) return;
  target.config.path = picked;
  target.config.format = 'parquet';
  const name = String(target.name || '');
  if (!name || name === 'Load file' || name.startsWith('Load ')) target.name = uniqueStepName(`Load ${basename(picked) || 'folder'}`, target.id);
  markDirty();
  renderSidebar();
  renderFlow(false);
  renderInspector();
  schedulePreview(20);
}

async function browseForSource(step) {
  const picked = await openFileBrowser({
    mode: 'file', title: 'Choose a data file', exts: DATA_EXTS,
    startDir: browserStartDir(step.config.path, state.projectDir),
    baseDir: state.path ? state.projectDir : null, allowUpload: true
  });
  if (!picked) return;
  const target = state.project.steps.find((item) => item.id === step.id);
  if (!target) return;
  target.config.path = picked;
  const name = String(target.name || '');
  if (!name || name === 'Load file' || name.startsWith('Load ')) target.name = uniqueStepName(`Load ${basename(picked)}`, target.id);
  markDirty();
  renderSidebar();
  renderFlow(false);
  renderInspector();
  schedulePreview(20);
}

/* --- SQL query --- */
STEP_RENDERERS.sql = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    let html = `<div class="form-block"><label class="field-label" for="sqlQuery">SQL query</label><textarea id="sqlQuery" class="textarea code-textarea sql-textarea" rows="10" spellcheck="false" autocomplete="off" placeholder="SELECT * FROM input">${esc(config.query || '')}</textarea><p class="field-hint">The previous step is a table named <code>input</code>. Use one SELECT query. Names with spaces need double quotes, for example <code>"unit price"</code>. Click a column to insert it.</p></div>`;
    if (columns.length) {
      html += `<div class="chip-label">Insert a column</div><div class="chip-row">${columns.map((column) => `<button type="button" class="col-chip" data-action="insert-sql-column" data-col="${esc(column)}" title="Insert this column name">${esc(column)}</button>`).join('')}</div>`;
    } else {
      html += callout('No input columns yet. Fix the previous step first.', 'warn', 'alert');
    }
    html += callout('The query runs in an in-memory DuckDB engine and cannot read files or change data. For SQL on a saved database, use <strong>Load from database</strong>.', 'info');
    return html;
  },
  bind(step) {
    const config = step.config;
    on('sqlQuery', 'input', (event) => {
      config.query = event.target.value;
      markDirty();
      renderFlow(false);
      schedulePreview(420);
    });
  }
};

/* --- Load from database --- */
STEP_RENDERERS.database = {
  render(step) {
    const config = step.config;
    const connections = Array.isArray(state.project.connections) ? state.project.connections : [];
    if (!config.mode) config.mode = 'table';
    const conn = dbConnectionById(config.connection);
    let html = '';
    if (!connections.length) {
      html += callout('No database connections are saved in this project yet. Add a SQLite, DuckDB, or PostgreSQL connection to load a table or run a query.', 'warn', 'alert');
      html += `<button type="button" class="btn btn-primary btn-block" data-action="db-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} New connection</button>`;
      html += `<div class="form-tip" style="margin-top:10px">${icon('info', 15)}<span>Connections are saved with the project. SQLite and DuckDB use a file on this computer. PostgreSQL uses a server you can reach.</span></div>`;
      return html;
    }
    const items = [{ value: '', label: 'Choose a saved connection…' }].concat(connections.map((item) => ({ value: item.id, label: `${item.name} · ${databaseKindName(item.kind)}` })));
    if (config.connection && !conn) items.push({ value: config.connection, label: `${config.connection} (not available)` });
    html += fieldHtml('Connection', `<div class="input-group"><div class="input-grow">${selectHtml('dbConnection', items, config.connection || '')}</div><button type="button" class="btn btn-secondary btn-compact" data-action="manage-connections" title="Manage saved connections">${icon('database', 15)} Manage</button></div>`, 'Connections are saved with the project.');
    if (config.connection && !conn) html += callout('This connection is not saved in this project anymore. Choose another connection, or open Manage to add one.', 'warn', 'alert');
    if (!conn) {
      html += `<button type="button" class="btn btn-secondary btn-block" data-action="db-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} Add a connection</button>`;
      return html;
    }
    html += fieldHtml('What to load', selectHtml('dbMode', [
      { value: 'table', label: 'Pick a table or view' }, { value: 'query', label: 'Run a SQL query' }
    ], config.mode), config.mode === 'query' ? 'The query runs each time the workflow previews or runs.' : 'Tables and views are read from the database when you choose a connection.');
    if (config.mode === 'query') {
      const placeholder = conn.kind === 'postgres' ? "SELECT * FROM public.orders WHERE status = 'Paid'" : conn.kind === 'duckdb' ? "SELECT * FROM read_parquet('data/orders.parquet')" : "SELECT * FROM orders WHERE status = 'Paid'";
      html += `<div class="form-block"><label class="field-label" for="dbQuery">SQL query</label><textarea id="dbQuery" class="textarea code-textarea sql-textarea" rows="8" spellcheck="false" autocomplete="off" placeholder="${esc(placeholder)}">${esc(config.query || '')}</textarea><p class="field-hint">Read-only. Use one SELECT query (WITH … SELECT is fine). Do not add a semicolon plus another statement.</p></div>`;
      html += callout('The query runs again every time this workflow previews or runs. Results are never written back to the database.', 'info');
    } else {
      const cache = state.dbTables[dbTablesKey(conn)];
      let tableControl;
      let tableHint = '';
      if (!cache || cache.status === 'loading') {
        tableControl = '<select id="dbTable" class="select" disabled><option value="">Loading tables…</option></select>';
      } else if (cache.status === 'error') {
        tableControl = '<select id="dbTable" class="select" disabled><option value="">Tables could not be loaded</option></select>';
      } else if (!cache.tables.length) {
        tableControl = '<select id="dbTable" class="select" disabled><option value="">No tables or views found</option></select>';
      } else {
        const currentKey = config.table ? (config.schema ? `${config.schema}.${config.table}` : config.table) : '';
        const tableItems = [{ value: '', label: 'Choose a table or view…' }].concat(cache.tables.map((item) => ({ value: dbTableKey(item), label: `${dbTableKey(item)} · ${item.type}` })));
        if (currentKey && !cache.tables.some((item) => dbTableKey(item) === currentKey)) tableItems.push({ value: currentKey, label: `${currentKey} (not in this database)` });
        tableControl = selectHtml('dbTable', tableItems, currentKey);
      }
      html += fieldHtml('Table or view', `<div class="input-group"><div class="input-grow">${tableControl}</div><button type="button" class="btn btn-secondary btn-compact" id="dbTableRefresh" title="Reload tables from the database" ${cache && cache.status === 'loading' ? 'disabled' : ''}>${icon('refresh', 15)} Refresh</button></div>`);
      if (cache && cache.status === 'error') {
        tableHint = `<div class="callout warn db-inline-callout">${icon('alert', 15)}<span><strong>Could not load tables.</strong> ${esc(cache.error)}</span></div><button type="button" class="btn btn-secondary btn-block" data-action="db-tables-retry" data-step-id="${esc(step.id)}">${icon('refresh', 15)} Try again</button>`;
      } else if (cache && cache.status === 'ready' && !cache.tables.length) {
        tableHint = callout('This database has no tables or views the connection can read. Switch to Run a SQL query to run a query directly.', 'info');
      } else if (cache && cache.status === 'ready' && config.table) {
        const currentKey = config.schema ? `${config.schema}.${config.table}` : config.table;
        if (!cache.tables.some((item) => dbTableKey(item) === currentKey)) tableHint = callout(`“${esc(currentKey)}” is not in this database now. Pick another table or refresh.`, 'warn', 'alert');
      }
      html += tableHint;
      html += '<p class="field-hint" style="margin-top:8px">Rows reload from the database each time the workflow previews or runs.</p>';
    }
    html += incrementalFieldsHtml(config);
    return html;
  },
  bind(step) {
    const config = step.config;
    const conn = dbConnectionById(config.connection);
    on('dbConnection', 'change', (event) => {
      config.connection = event.target.value;
      config.schema = '';
      config.table = '';
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('dbMode', 'change', (event) => {
      config.mode = event.target.value;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('dbQuery', 'input', (event) => {
      config.query = event.target.value;
      markDirty();
      renderFlow(false);
      schedulePreview(420);
    });
    bindIncrementalFields(config);
    if (!conn || (config.mode || 'table') !== 'table') return;
    const cache = state.dbTables[dbTablesKey(conn)];
    if (!cache) {
      fetchDbTables(conn);
      renderInspector();
      return;
    }
    on('dbTable', 'change', (event) => {
      const value = event.target.value;
      const match = (cache.tables || []).find((item) => dbTableKey(item) === value);
      if (match) { config.schema = match.schema || ''; config.table = match.name; }
      else if (!value) { config.schema = ''; config.table = ''; }
      markDirty();
      renderFlow(false);
      schedulePreview(70);
    });
    on('dbTableRefresh', 'click', () => {
      fetchDbTables(conn, { force: true });
      renderInspector();
      schedulePreview(20);
    });
  }
};

/* --- Load from API --- */
const API_METHOD_ITEMS = [
  { value: 'GET', label: 'GET — read data' },
  { value: 'POST', label: 'POST — send data' },
  { value: 'PUT', label: 'PUT — replace data' },
  { value: 'PATCH', label: 'PATCH — update data' },
  { value: 'DELETE', label: 'DELETE — remove data' }
];

function syncApiParamsFromForm(step) {
  if (!step || step.type !== 'api') return;
  const config = step.config || {};
  if (!Array.isArray(config.params)) config.params = [];
  $$('[data-api-param-name]').forEach((input) => {
    const index = Number(input.dataset.apiParamName);
    if (config.params[index]) config.params[index].name = input.value;
  });
  $$('[data-api-param-value]').forEach((input) => {
    const index = Number(input.dataset.apiParamValue);
    if (config.params[index]) config.params[index].value = input.value;
  });
}

function apiStepHelperFor(stepId) {
  if (!apiStepHelper || apiStepHelper.stepId !== stepId) {
    apiStepHelper = { stepId, sample: null, columns: null, rows: null, tabs: [], datasets: [], tables: [], loading: '', error: '' };
  }
  return apiStepHelper;
}

function apiChipsHtml(items, attr, selected) {
  if (!Array.isArray(items) || !items.length) return '';
  return `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px">${items.map((item) => `<button type="button" class="btn btn-secondary btn-sm" ${attr}="${esc(item)}" ${selected === item ? 'aria-pressed="true"' : ''}>${esc(item)}</button>`).join('')}</div>`;
}

function apiSampleRowsHtml(columns, rows) {
  const cols = Array.isArray(columns) ? columns : [];
  if (!cols.length || !Array.isArray(rows) || !rows.length) return '';
  const head = cols.map((c) => `<th>${esc(c)}</th>`).join('');
  const body = rows.map((row) => `<tr>${cols.map((_, i) => `<td>${esc(formatDiffValue(Array.isArray(row) ? row[i] : ''))}</td>`).join('')}</tr>`).join('');
  return `<div class="diff-table-wrap" style="margin-top:8px"><table class="diff-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function apiSampleHtml(step) {
  const helper = apiStepHelper && apiStepHelper.stepId === step.id ? apiStepHelper : null;
  const loading = helper && helper.loading === 'sample';
  let html = `<div class="form-block"><button type="button" class="btn btn-secondary btn-block" id="apiSampleBtn" ${loading ? 'disabled' : ''}>${loading ? '<span class="mini-spinner"></span> Reading sample…' : `${icon('check', 15)} Test with sample read`}</button><p class="field-hint">Reads the step settings now and shows the column names and the first rows. Up to 5 rows are shown; nothing is written.</p>`;
  if (helper && helper.sample) html += `<div class="conn-test show ok" style="margin-top:8px">${icon('check', 15)}<span>${esc(helper.sample)}</span></div>`;
  if (helper && helper.columns && helper.rows && helper.rows.length) html += apiSampleRowsHtml(helper.columns, helper.rows);
  if (helper && helper.error) html += `<div class="conn-test show error" style="margin-top:8px">${icon('alert', 15)}<span>${esc(helper.error)}</span></div>`;
  html += '</div>';
  return html;
}

async function runApiStepHelper(step, kind) {
  const config = step.config || {};
  const conn = apiConnectionById(config.connection);
  if (!conn) return;
  const helper = apiStepHelperFor(step.id);
  helper.loading = kind;
  helper.error = '';
  renderInspector();
  try {
    const common = { connection: conn, project_dir: state.projectDir || null };
    if (kind === 'sample') {
      const result = await postJson('/api/apis/sample', { ...common, config });
      const current = apiStepHelperFor(step.id);
      const cols = Array.isArray(result.columns) ? result.columns : [];
      const rows = Array.isArray(result.rows) ? result.rows : [];
      const notes = Array.isArray(result.warnings) ? result.warnings : [];
      current.columns = cols;
      current.rows = rows;
      current.sample = `${result.message || 'Sample read OK.'}${cols.length ? ` Columns: ${cols.join(', ')}.` : ''}${notes.length ? ` ${notes.join(' ')}` : ''}`;
    } else if (kind === 'tabs') {
      const result = await postJson('/api/apis/picker', { ...common, what: 'sheets', spreadsheet_id: config.spreadsheet_id || '' });
      const current = apiStepHelperFor(step.id);
      current.tabs = Array.isArray(result.items) ? result.items : [];
      if (!current.tabs.length) current.error = 'The spreadsheet has no sheet tabs.';
    } else if (kind === 'datasets') {
      const result = await postJson('/api/apis/picker', { ...common, what: 'bigquery_datasets', project: config.project || '' });
      const current = apiStepHelperFor(step.id);
      current.datasets = Array.isArray(result.items) ? result.items : [];
      if (!current.datasets.length) current.error = 'No datasets were found in this project.';
    } else if (kind === 'tables') {
      if (!String(config.dataset || '').trim()) {
        apiStepHelperFor(step.id).error = 'Enter a dataset name first.';
        return;
      }
      const result = await postJson('/api/apis/picker', { ...common, what: 'bigquery_tables', project: config.project || '', dataset: config.dataset || '' });
      const current = apiStepHelperFor(step.id);
      current.tables = Array.isArray(result.items) ? result.items : [];
      if (!current.tables.length) current.error = 'No tables were found in this dataset.';
    }
  } catch (error) {
    apiStepHelperFor(step.id).error = error.message || 'The request failed.';
  } finally {
    const current = apiStepHelperFor(step.id);
    if (current.loading === kind) current.loading = '';
    renderInspector();
  }
}

function apiRequestControlsHtml(config) {
  let html = '<div class="form-section-row"><span class="form-section-title">Request controls</span></div>';
  html += `<div class="field-row">${fieldHtml('Timeout (seconds)', `<input id="apiTimeout" class="text-input" type="number" min="1" max="120" step="1" value="${esc(config.timeout ?? '')}" placeholder="Connection default" autocomplete="off">`)}${fieldHtml('Retries', `<input id="apiRetries" class="text-input" type="number" min="0" max="5" step="1" value="${esc(config.retries ?? 0)}" autocomplete="off">`)}</div>`;
  html += fieldHtml('Retry backoff (seconds)', `<input id="apiRetryBackoff" class="text-input" type="number" min="0" max="10" step="0.1" value="${esc(config.retry_backoff ?? 0.5)}" autocomplete="off">`, 'Retries apply to HTTP 429, 500, 502, 503, and 504 and to connection timeouts. The wait doubles after each try.');
  return html;
}

STEP_RENDERERS.api = {
  render(step) {
    const config = step.config;
    const connections = Array.isArray(state.project.api_connections) ? state.project.api_connections : [];
    const conn = apiConnectionById(config.connection);
    let html = '';
    if (!connections.length) {
      html += callout('No API connections are saved in this project yet. Add a base URL and sign-in details to call a web API.', 'warn', 'alert');
      html += `<button type="button" class="btn btn-primary btn-block" data-action="api-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} New API connection</button>`;
      html += `<div class="form-tip" style="margin-top:10px">${icon('info', 15)}<span>API connections are saved with the project. Load steps read JSON, XML, or CSV responses.</span></div>`;
      return html;
    }
    const connectionLabel = (item) => {
      const provider = apiProvider(item);
      if (provider === 'rest') return `${item.name} · ${item.base_url || 'no base URL'}`;
      return `${item.name} · ${API_PROVIDER_LABEL[provider]}`;
    };
    const items = [{ value: '', label: 'Choose a saved API connection…' }].concat(connections.map((item) => ({ value: item.id, label: connectionLabel(item) })));
    if (config.connection && !conn) items.push({ value: config.connection, label: `${config.connection} (not available)` });
    html += fieldHtml('Connection', `<div class="input-group"><div class="input-grow">${selectHtml('apiConnection', items, config.connection || '')}</div><button type="button" class="btn btn-secondary btn-compact" data-action="manage-apis" title="Manage saved API connections">${icon('api', 15)} Manage</button></div>`, 'API connections are saved with the project.');
    if (config.connection && !conn) html += callout('This API connection is not saved in this project anymore. Choose another connection, or open Manage to add one.', 'warn', 'alert');
    if (!conn) {
      html += `<button type="button" class="btn btn-secondary btn-block" data-action="api-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} Add an API connection</button>`;
      return html;
    }
    const provider = apiProvider(conn);
    if (provider === 'google_sheets') {
      html += callout('Preview and Run both read the sheet with the service account read-only scope.', 'info');
      html += fieldHtml('Spreadsheet ID or URL', `<input id="apiSpreadsheetId" class="text-input" value="${esc(config.spreadsheet_id || '')}" placeholder="1AbC... or https://docs.google.com/spreadsheets/d/.../edit" autocomplete="off" spellcheck="false">`, 'Paste the full Google Sheets URL or the spreadsheet ID.');
      html += fieldHtml('Range', `<input id="apiSheetRange" class="text-input" value="${esc(config.range || '')}" placeholder="Sheet1!A1:E" autocomplete="off" spellcheck="false">`, 'Use an A1 range such as <code>Sheet1!A1:E</code> or <code>Sheet1</code>. Leave blank to read <code>A:Z</code> on the first sheet. The first row becomes the column names.');
      html += fieldHtml('Values', selectHtml('apiSheetValueRender', [
        { value: 'unformatted', label: 'Unformatted values (numbers and true/false)' }, { value: 'formatted', label: 'Formatted text (as shown in the sheet)' }
      ], config.value_render || 'unformatted'));
      const sheetsHelper = apiStepHelper && apiStepHelper.stepId === step.id ? apiStepHelper : null;
      const selectedTab = String(config.range || '').split('!')[0];
      html += `<div class="form-block"><label class="field-label">Sheet tabs</label>${apiChipsHtml(sheetsHelper && sheetsHelper.tabs, 'data-api-tab', selectedTab)}<button type="button" class="btn btn-secondary btn-sm" id="apiLoadTabsBtn" ${sheetsHelper && sheetsHelper.loading === 'tabs' ? 'disabled' : ''}>${sheetsHelper && sheetsHelper.loading === 'tabs' ? 'Loading…' : 'Load sheet names'}</button><p class="field-hint">Load tab names from the spreadsheet, then click one to fill the range.</p></div>`;
      html += apiRequestControlsHtml(config);
      html += apiSampleHtml(step);
      return html;
    }
    if (provider === 'bigquery') {
      html += callout('Preview and Run both run the query with the service account read-only scope.', 'info');
      html += fieldHtml('Project ID (optional)', `<input id="apiBigQueryProject" class="text-input" value="${esc(config.project || '')}" placeholder="my-project" autocomplete="off" spellcheck="false">`, 'Leave blank to use the <code>project_id</code> from the service account key.');
      const bigHelper = apiStepHelper && apiStepHelper.stepId === step.id ? apiStepHelper : null;
      html += `<div class="form-block"><label class="field-label" for="apiBigDataset">Dataset (optional)</label><input id="apiBigDataset" class="text-input" value="${esc(config.dataset || '')}" placeholder="sales" autocomplete="off" spellcheck="false"><p class="field-hint">Used by the table picker and the Send to API step. The SQL query sets its own table path.</p><div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px"><button type="button" class="btn btn-secondary btn-sm" id="apiLoadDatasetsBtn" ${bigHelper && bigHelper.loading === 'datasets' ? 'disabled' : ''}>${bigHelper && bigHelper.loading === 'datasets' ? 'Loading…' : 'Load datasets'}</button><button type="button" class="btn btn-secondary btn-sm" id="apiLoadTablesBtn" ${bigHelper && bigHelper.loading === 'tables' ? 'disabled' : ''}>${bigHelper && bigHelper.loading === 'tables' ? 'Loading…' : 'Load tables'}</button></div>${apiChipsHtml(bigHelper && bigHelper.datasets, 'data-api-dataset', config.dataset || '')}${apiChipsHtml(bigHelper && bigHelper.tables, 'data-api-table', '')}</div>`;
      html += `<div class="form-block"><label class="field-label" for="apiBigQuerySql">SQL query</label><textarea id="apiBigQuerySql" class="textarea code-textarea sql-textarea" rows="6" spellcheck="false" autocomplete="off" placeholder="SELECT * FROM \`my-project.dataset.table\` LIMIT 100">${esc(config.sql || '')}</textarea><p class="field-hint">Use standard SQL and the table path with backticks. Reading stops after <strong>Max rows</strong> and shows a warning when more rows exist.</p></div>`;
      html += `<div class="field-row">${fieldHtml('Location (optional)', `<input id="apiBigQueryLocation" class="text-input" value="${esc(config.location || '')}" placeholder="US" autocomplete="off" spellcheck="false">`, 'Dataset location such as <code>US</code> or <code>EU</code>.')}${fieldHtml('Max rows', `<input id="apiBigQueryMaxRows" class="text-input" type="number" min="1" max="1000000" step="1" value="${esc(config.max_rows ?? 10000)}" autocomplete="off">`)}</div>`;
      html += apiRequestControlsHtml(config);
      html += apiSampleHtml(step);
      return html;
    }
    if (provider === 'airtable') {
      html += callout('Preview and Run both read records with the personal access token. Writes are not available for Airtable.', 'info');
      html += fieldHtml('Base ID or URL', `<input id="apiAirtableBase" class="text-input" value="${esc(config.base_id || '')}" placeholder="appAbC123 or https://airtable.com/appAbC123/tblXYZ/viwMain" autocomplete="off" spellcheck="false">`, 'Paste the Airtable base URL or the base ID. A table ID in the URL is used when Table is blank.');
      html += fieldHtml('Table name or ID', `<input id="apiAirtableTable" class="text-input" value="${esc(config.table || '')}" placeholder="Orders or tblXYZ" autocomplete="off" spellcheck="false">`);
      html += fieldHtml('View (optional)', `<input id="apiAirtableView" class="text-input" value="${esc(config.view || '')}" placeholder="viwMain" autocomplete="off" spellcheck="false">`, 'Read only records in this view. Leave blank to read all records in the table.');
      html += fieldHtml('Max rows', `<input id="apiAirtableMaxRows" class="text-input" type="number" min="1" max="100000" step="1" value="${esc(config.max_rows ?? 1000)}" autocomplete="off">`, 'Reading stops after this many rows and shows a warning when more rows exist.');
      html += apiRequestControlsHtml(config);
      html += apiSampleHtml(step);
      return html;
    }
    if (!Array.isArray(config.params)) config.params = [];
    if (!config.method) config.method = 'GET';
    const method = String(config.method || 'GET').toUpperCase();
    const sendsBody = ['POST', 'PUT', 'PATCH'].includes(method);
    html += fieldHtml('Method', selectHtml('apiMethod', API_METHOD_ITEMS, method));
    if (method === 'GET') {
      html += callout('GET requests run in preview and when you press Run.', 'info');
    } else {
      html += callout(`<strong>Preview does not send ${esc(method)} requests.</strong> Press Run to send this request. Preview shows no rows for this step.`, 'warn', 'alert');
    }
    const baseHint = conn.base_url ? `Added to the base URL <code>${esc(conn.base_url)}</code>.` : 'Added to the connection base URL.';
    html += fieldHtml('Path or full URL', `<input id="apiPath" class="text-input" value="${esc(config.path || '')}" placeholder="/customers" autocomplete="off" spellcheck="false">`, `${baseHint} Use a full <code>http://</code> or <code>https://</code> URL to call another host. Leave blank to call the base URL.`);
    html += `<div class="form-block api-kv"><div class="form-section-row"><span class="form-section-title">Query parameters</span><span class="count-badge">${config.params.length}</span></div>`;
    config.params.forEach((param, i) => {
      html += `<div class="api-kv-row"><input class="text-input" data-api-param-name="${i}" value="${esc(param.name || '')}" placeholder="name" aria-label="Query parameter name" autocomplete="off" spellcheck="false"><input class="text-input" data-api-param-value="${i}" value="${esc(param.value ?? '')}" placeholder="value" aria-label="Query parameter value" autocomplete="off" spellcheck="false"><button type="button" class="icon-btn tiny subtle danger-hover" data-action="api-remove-param" data-index="${i}" title="Remove parameter">${icon('x', 14)}</button></div>`;
    });
    const envKey = '${API_KEY}';
    html += `<button type="button" class="btn btn-dashed" data-action="api-add-param">${icon('plus', 15)} Add parameter</button><p class="field-hint">Values can use environment variables, such as <code>${esc(envKey)}</code>. Set them in your environment or in a <code>.env</code> file in the project folder.</p></div>`;
    if (sendsBody) {
      const bodyType = config.body_type || 'json';
      html += fieldHtml('Body type', selectHtml('apiBodyType', [{ value: 'json', label: 'JSON' }, { value: 'text', label: 'Plain text' }], bodyType));
      const placeholder = bodyType === 'text' ? 'Plain text body' : '{"name": "Ada"}';
      html += `<div class="form-block"><label class="field-label" for="apiBody">Request body</label><textarea id="apiBody" class="textarea code-textarea sql-textarea" rows="6" spellcheck="false" autocomplete="off" placeholder="${esc(placeholder)}">${esc(config.body || '')}</textarea><p class="field-hint">${bodyType === 'text' ? 'Sent as plain text.' : 'Must be valid JSON. It is checked before the request is sent.'} Leave blank to send no body.</p></div>`;
    }
    const pagination = config.pagination || 'none';
    html += '<div class="form-section-row"><span class="form-section-title">Pagination</span></div>';
    html += fieldHtml('Read pages', selectHtml('apiPagination', [{ value: 'none', label: 'Read one response' }, { value: 'page', label: 'Page number (page 1, 2, 3…)' }, { value: 'offset', label: 'Row offset (0, 100, 200…)' }], pagination), 'Pagination works with GET requests only.');
    if (pagination !== 'none') {
      if (pagination === 'page') {
        html += `<div class="field-row">${fieldHtml('Page parameter', `<input id="apiPageParam" class="text-input" value="${esc(config.page_param ?? 'page')}" placeholder="page" autocomplete="off" spellcheck="false">`)}${fieldHtml('First page', `<input id="apiPageStart" class="text-input" type="number" step="1" value="${esc(config.page_start ?? 1)}" autocomplete="off">`)}</div>`;
      } else {
        html += fieldHtml('Offset parameter', `<input id="apiOffsetParam" class="text-input" value="${esc(config.offset_param ?? 'offset')}" placeholder="offset" autocomplete="off" spellcheck="false">`);
      }
      html += `<div class="field-row">${fieldHtml('Size parameter', `<input id="apiPageSizeParam" class="text-input" value="${esc(config.page_size_param ?? 'page_size')}" placeholder="page_size" autocomplete="off" spellcheck="false">`)}${fieldHtml('Rows per page', `<input id="apiPageSize" class="text-input" type="number" min="1" step="1" value="${esc(config.page_size ?? 100)}" autocomplete="off">`)}</div>`;
      html += fieldHtml('Maximum pages', `<input id="apiMaxPages" class="text-input" type="number" min="1" step="1" value="${esc(config.max_pages ?? 50)}" autocomplete="off">`, 'Reading stops early when a page has fewer rows than the page size or has no rows.');
      html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="apiResume" class="chk" ${config.resume ? 'checked' : ''}><span>Resume from where the last Run stopped</span></label><p class="field-hint">On Run, the next page is saved after each page and cleared when all pages are read. Use it after a stopped or failed load.</p></div>`;
    }
    html += '<div class="form-section-row"><span class="form-section-title">Request controls</span></div>';
    html += `<div class="field-row">${fieldHtml('Timeout (seconds)', `<input id="apiTimeout" class="text-input" type="number" min="1" max="120" step="1" value="${esc(config.timeout ?? '')}" placeholder="Connection default" autocomplete="off">`)}${fieldHtml('Retries', `<input id="apiRetries" class="text-input" type="number" min="0" max="5" step="1" value="${esc(config.retries ?? 0)}" autocomplete="off">`)}</div>`;
    html += fieldHtml('Retry backoff (seconds)', `<input id="apiRetryBackoff" class="text-input" type="number" min="0" max="10" step="0.1" value="${esc(config.retry_backoff ?? 0.5)}" autocomplete="off">`, 'Retries apply to HTTP 429, 500, 502, 503, and 504 and to connection timeouts. The wait doubles after each try.');
    const format = config.response_format || 'auto';
    html += '<div class="form-section-row"><span class="form-section-title">Response</span></div>';
    html += fieldHtml('Response format', selectHtml('apiResponseFormat', [
      { value: 'auto', label: 'Auto-detect from response' }, { value: 'json', label: 'JSON' }, { value: 'xml', label: 'XML' }, { value: 'csv', label: 'CSV' }
    ], format), 'Auto-detect looks at the Content-Type header and the first character of the response.');
    if (format !== 'csv') {
      const isXmlOnly = format === 'xml';
      const pathHint = isXmlOnly
        ? 'Slash path to the row elements, such as <code>orders/order</code> or <code>//order</code>. Leave blank to use the first repeated element.'
        : 'Dot or bracket path to the records list, such as <code>data.items</code> or <code>data.items[0].rows</code>. For XML, use a slash path such as <code>orders/order</code>. Leave blank to use the root or a single list value.';
      html += fieldHtml(isXmlOnly ? 'Row element path' : 'Records path', `<input id="apiRecordPath" class="text-input" value="${esc(config.record_path || '')}" placeholder="${isXmlOnly ? 'orders/order' : 'data.items'}" autocomplete="off" spellcheck="false">`, pathHint);
    }
    if (format === 'auto' || format === 'json') {
      html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="apiFlatten" class="chk" ${config.flatten !== false ? 'checked' : ''}><span>Flatten nested JSON objects into dotted columns</span></label><p class="field-hint">Lists stay as compact JSON text. For XML, nested elements and <code>@attribute</code> columns are always flattened.</p></div>`;
    }
    if (method === 'GET') {
      html += apiSampleHtml(step);
    } else {
      html += `<div class="form-block"><p class="field-hint">Sample read works with GET requests only. Press Run to send ${esc(method)} requests.</p></div>`;
    }
    return html;
  },
  bind(step) {
    const config = step.config;
    on('apiConnection', 'change', (event) => {
      config.connection = event.target.value;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('apiMethod', 'change', (event) => {
      config.method = event.target.value;
      if (!config.body_type) config.body_type = 'json';
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('apiPath', 'input', (event) => {
      config.path = event.target.value;
      markDirty();
      renderFlow(false);
      schedulePreview(420);
    });
    $$('[data-api-param-name], [data-api-param-value]').forEach((input) => {
      input.addEventListener('input', () => {
        syncApiParamsFromForm(step);
        markDirty();
        renderFlow(false);
        schedulePreview(420);
      });
    });
    on('apiBodyType', 'change', (event) => {
      config.body_type = event.target.value;
      markDirty();
      renderInspector();
      schedulePreview(70);
    });
    on('apiBody', 'input', (event) => {
      config.body = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    on('apiResponseFormat', 'change', (event) => {
      config.response_format = event.target.value;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('apiRecordPath', 'input', (event) => {
      config.record_path = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    on('apiFlatten', 'change', (event) => {
      config.flatten = event.target.checked;
      markDirty();
      schedulePreview(70);
    });
    on('apiPagination', 'change', (event) => {
      config.pagination = event.target.value;
      if (!config.page_param) config.page_param = 'page';
      if (config.page_start == null) config.page_start = 1;
      if (!config.page_size_param) config.page_size_param = 'page_size';
      if (config.page_size == null) config.page_size = 100;
      if (!config.offset_param) config.offset_param = 'offset';
      if (config.max_pages == null) config.max_pages = 50;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(80);
    });
    const bindText = (id, key) => on(id, 'input', (event) => { config[key] = event.target.value; markDirty(); renderFlow(false); schedulePreview(380); });
    const bindNumber = (id, key) => on(id, 'input', (event) => { const raw = event.target.value.trim(); const n = Number(raw); config[key] = raw === '' ? '' : (Number.isFinite(n) ? Math.round(n) : raw); markDirty(); schedulePreview(380); });
    bindText('apiSpreadsheetId', 'spreadsheet_id');
    bindText('apiSheetRange', 'range');
    on('apiSheetValueRender', 'change', (event) => { config.value_render = event.target.value; markDirty(); schedulePreview(80); });
    bindText('apiBigQueryProject', 'project');
    bindText('apiBigQuerySql', 'sql');
    bindText('apiBigQueryLocation', 'location');
    bindNumber('apiBigQueryMaxRows', 'max_rows');
    bindText('apiPageParam', 'page_param');
    bindNumber('apiPageStart', 'page_start');
    bindText('apiPageSizeParam', 'page_size_param');
    bindNumber('apiPageSize', 'page_size');
    bindText('apiOffsetParam', 'offset_param');
    bindNumber('apiMaxPages', 'max_pages');
    on('apiResume', 'change', (event) => { config.resume = event.target.checked; markDirty(); schedulePreview(70); });
    bindNumber('apiTimeout', 'timeout');
    bindNumber('apiRetries', 'retries');
    on('apiRetryBackoff', 'input', (event) => {
      const raw = event.target.value.trim();
      const value = Number(raw);
      config.retry_backoff = raw === '' ? 0.5 : (Number.isFinite(value) ? value : raw);
      markDirty();
      schedulePreview(380);
    });
    bindText('apiAirtableBase', 'base_id');
    bindText('apiAirtableTable', 'table');
    bindText('apiAirtableView', 'view');
    bindNumber('apiAirtableMaxRows', 'max_rows');
    bindText('apiBigDataset', 'dataset');
    on('apiLoadTabsBtn', 'click', () => runApiStepHelper(step, 'tabs'));
    on('apiLoadDatasetsBtn', 'click', () => runApiStepHelper(step, 'datasets'));
    on('apiLoadTablesBtn', 'click', () => runApiStepHelper(step, 'tables'));
    on('apiSampleBtn', 'click', () => runApiStepHelper(step, 'sample'));
    $$('[data-api-tab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        config.range = `${btn.dataset.apiTab}!A1:Z`;
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(80);
      });
    });
    $$('[data-api-dataset]').forEach((btn) => {
      btn.addEventListener('click', () => {
        config.dataset = btn.dataset.apiDataset;
        apiStepHelperFor(step.id).tables = [];
        markDirty();
        runApiStepHelper(step, 'tables');
      });
    });
    $$('[data-api-table]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const dataset = String(config.dataset || '').trim();
        if (!dataset) return;
        const project = String(config.project || '').trim();
        const tablePath = project ? `${project}.${dataset}.${btn.dataset.apiTable}` : `${dataset}.${btn.dataset.apiTable}`;
        config.sql = `SELECT * FROM \`${tablePath}\` LIMIT 100`;
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(80);
      });
    });
  }
};

/* --- Filter rows --- */
STEP_RENDERERS.filter = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.conditions)) config.conditions = [];
    let html = fieldHtml('Match', selectHtml('filterMatch', [{ value: 'all', label: 'All conditions (AND)' }, { value: 'any', label: 'Any condition (OR)' }], config.match || 'all'));
    html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="filterCase" class="chk" ${config.case_sensitive ? 'checked' : ''}><span>Case-sensitive text matching</span></label></div>`;
    html += `<div class="form-section-row"><span class="form-section-title">Conditions</span><span class="count-badge">${config.conditions.length}</span></div>`;
    if (!config.conditions.length) html += callout('No conditions yet. Every row passes through until you add one.', 'info');
    config.conditions.forEach((cond, i) => {
      const op = cond.op || 'eq';
      const needsValue = !['is_empty', 'not_empty'].includes(op);
      html += `<div class="rule-card">
        <div class="rule-top"><span class="rule-num">${i + 1}</span><div class="rule-grow">${columnSelectHtml(`condCol${i}`, columns, cond.column, { placeholder: 'Choose a column…' })}</div><button type="button" class="icon-btn tiny subtle danger-hover" data-action="remove-condition" data-index="${i}" title="Remove condition">${icon('x', 14)}</button></div>
        <div class="rule-bottom">${selectHtml(`condOp${i}`, FILTER_OP_ITEMS, op)}${needsValue ? `<input id="condVal${i}" class="text-input" value="${esc(cond.value ?? '')}" placeholder="${esc(filterValuePlaceholder(op))}" autocomplete="off" spellcheck="false">` : `<span class="rule-novalue">No value needed</span>`}</div>
      </div>`;
    });
    html += `<button type="button" class="btn btn-dashed" data-action="add-condition" ${columns.length ? '' : 'disabled'}>${icon('plus', 15)} Add condition</button>`;
    if (!columns.length) html += `<div style="margin-top:10px">${callout('There are no input columns yet. Fix the previous step, then return here to choose columns.', 'warn', 'alert')}</div>`;
    return html;
  },
  bind(step) {
    const config = step.config;
    on('filterMatch', 'change', (event) => { config.match = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
    on('filterCase', 'change', (event) => { config.case_sensitive = event.target.checked; markDirty(); schedulePreview(70); });
    (config.conditions || []).forEach((cond, i) => {
      on(`condCol${i}`, 'change', (event) => { cond.column = event.target.value; markDirty(); renderFlow(false); schedulePreview(90); });
      on(`condOp${i}`, 'change', (event) => { cond.op = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(70); });
      on(`condVal${i}`, 'input', (event) => { cond.value = event.target.value; markDirty(); renderFlow(false); schedulePreview(380); });
    });
  }
};

/* --- Choose columns --- */
STEP_RENDERERS.select = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.columns)) config.columns = [...columns];
    const all = config.columns;
    const validKept = all.filter((name, i) => columns.includes(name) && all.indexOf(name) === i);
    const stale = all.filter((name, i) => !columns.includes(name) && all.indexOf(name) === i);
    const keptSet = new Set(validKept);
    const rest = columns.filter((name) => !keptSet.has(name));
    let html = `<div class="form-section-row"><span class="form-section-title">Columns to keep</span><div class="mini-actions"><button type="button" class="link-btn" data-action="select-all-columns">Select all</button><button type="button" class="link-btn" data-action="select-no-columns">Clear</button></div></div>`;
    if (!columns.length && !stale.length) html += callout('No input columns are available yet. Fix the previous step first.', 'warn', 'alert');
    validKept.forEach((name, order) => {
      html += `<div class="check-row is-checked"><label class="check-main"><input type="checkbox" class="chk select-col-check" data-col="${esc(name)}" checked><span class="col-name">${esc(name)}</span></label><div class="row-move"><button type="button" class="icon-btn tiny" data-action="move-col" data-col="${esc(name)}" data-dir="-1" ${order === 0 ? 'disabled' : ''} title="Move up">${icon('arrowUp', 13)}</button><button type="button" class="icon-btn tiny" data-action="move-col" data-col="${esc(name)}" data-dir="1" ${order === validKept.length - 1 ? 'disabled' : ''} title="Move down">${icon('arrowDown', 13)}</button></div></div>`;
    });
    stale.forEach((name) => {
      html += `<div class="check-row is-stale"><div class="check-main"><span class="stale-tag">Missing</span><span class="col-name">${esc(name)}</span></div><button type="button" class="icon-btn tiny subtle danger-hover" data-action="drop-stale-col" data-col="${esc(name)}" title="Remove this missing column">${icon('x', 14)}</button></div>`;
    });
    rest.forEach((name) => {
      html += `<div class="check-row"><label class="check-main"><input type="checkbox" class="chk select-col-check" data-col="${esc(name)}"><span class="col-name">${esc(name)}</span></label></div>`;
    });
    if (columns.length || stale.length) html += `<p class="field-hint spaced">Checked columns become the output, in this order. Use the arrows to move a kept column.</p>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    $$('.select-col-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const col = checkbox.dataset.col;
        const current = Array.isArray(config.columns) ? config.columns : [...inputColumnsAt(index)];
        let kept = current.filter((name) => name !== col);
        if (checkbox.checked) kept.push(col);
        config.columns = kept;
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
  }
};

/* --- Rename columns --- */
STEP_RENDERERS.rename = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    const renames = Array.isArray(config.renames) ? config.renames : (config.renames = []);
    let html = '';
    if (!columns.length) html += callout('No input columns are available yet. Fix the previous step first.', 'warn', 'alert');
    columns.forEach((column) => {
      const entry = renames.find((item) => item && item.from === column);
      html += `<div class="rename-row"><span class="rename-from" title="${esc(column)}">${esc(column)}</span><span class="rename-arrow">${icon('chevronRight', 14)}</span><input class="text-input rename-input" data-col="${esc(column)}" value="${esc(entry ? entry.to || '' : '')}" placeholder="Keep name" autocomplete="off" spellcheck="false"></div>`;
    });
    const stale = renames.filter((item) => item && item.from && !columns.includes(item.from));
    stale.forEach((item) => {
      html += `<div class="rename-row"><span class="stale-tag">Missing</span><span class="rename-from" title="${esc(item.from)}">${esc(item.from)}</span><span class="rename-arrow">${icon('chevronRight', 14)}</span><span class="rename-to-stale">${esc(item.to || '')}</span><button type="button" class="icon-btn tiny subtle danger-hover" data-action="drop-stale-rename" data-from="${esc(item.from)}" title="Remove this missing rename">${icon('x', 14)}</button></div>`;
    });
    if (columns.length) html += `<p class="field-hint spaced">Leave a field blank to keep the current name. Names must stay unique.</p>`;
    return html;
  },
  bind(step) {
    const config = step.config;
    $$('.rename-input').forEach((input) => {
      input.addEventListener('input', () => {
        const col = input.dataset.col;
        let list = Array.isArray(config.renames) ? config.renames.filter((item) => item && item.from !== col) : [];
        const value = input.value;
        if (value.trim() !== '' && value !== col) list.push({ from: col, to: value });
        config.renames = list;
        markDirty();
        renderFlow(false);
        schedulePreview(380);
      });
    });
  }
};

/* --- Add or edit a column --- */
STEP_RENDERERS.derive = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    const kind = config.type || 'auto';
    let html = fieldHtml('Column name', `<input id="deriveColumn" class="text-input" value="${esc(config.column || '')}" placeholder="new_column" autocomplete="off" spellcheck="false">`, 'Use a new name to add a column, or an existing name to replace its values.');
    html += fieldHtml('Value type', selectHtml('deriveType', [
      { value: 'auto', label: 'Detect automatically' }, { value: 'text', label: 'Text' }, { value: 'number', label: 'Number (decimals allowed)' }, { value: 'integer', label: 'Whole number' }
    ], kind));
    html += `<div class="form-block"><label class="field-label" for="deriveExpression">Expression</label><textarea id="deriveExpression" class="textarea code-textarea" rows="4" spellcheck="false" autocomplete="off" placeholder="round([units] * [unit_price], 2)">${esc(config.expression || '')}</textarea><div id="exprStatus" class="expr-status"></div><div id="exprSuggest" class="expr-suggest"></div></div>`;
    if (columns.length) {
      html += `<div class="chip-label">Insert a column</div><div class="chip-row">${columns.map((column) => `<button type="button" class="col-chip" data-action="insert-column-token" data-col="${esc(column)}" title="Insert [${esc(column)}]">${esc(column)}</button>`).join('')}</div>`;
    }
    html += `<div class="fx-help"><div class="fx-help-title">${icon('sparkles', 14)} Formula basics</div><code>[Column]</code> refers to a column. Use <code>+ - * /</code> and parentheses. Empty values give an empty result in math. Round with <code>round(x, 2)</code> or branch with <code>ifelse(cond, yes, no)</code>.<details class="fx-details"><summary>All functions</summary><div class="fx-list">${FUNCTIONS_HELP.map(([signature, help]) => `<div class="fx-item"><code>${esc(signature)}</code><span>${esc(help)}</span></div>`).join('')}</div></details></div>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    on('deriveColumn', 'input', (event) => { config.column = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('deriveType', 'change', (event) => { config.type = event.target.value; markDirty(); schedulePreview(70); });
    on('deriveExpression', 'input', (event) => { config.expression = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    setupExpressionHelp(step, index);
  }
};

function setupExpressionHelp(step, index) {
  const ta = document.getElementById('deriveExpression');
  const status = document.getElementById('exprStatus');
  const suggest = document.getElementById('exprSuggest');
  if (!ta || !status || !suggest) return;
  const config = step.config;
  const columns = inputColumnsAt(index);
  let timer = null;
  let currentSuggestions = [];
  const validate = () => {
    const expression = String(ta.value || '').trim();
    if (!expression) { status.textContent = ''; status.className = 'expr-status'; return; }
    postJson('/api/validate-expression', { expression, columns }).then((data) => {
      if (!ta.isConnected || String(ta.value || '').trim() !== expression) return;
      status.className = `expr-status ${data.ok ? 'ok' : 'error'}`;
      status.textContent = data.ok ? 'Expression is valid.' : (data.error || 'Expression is not valid.');
    }).catch((error) => {
      if (!ta.isConnected) return;
      status.className = 'expr-status error';
      status.textContent = error.message || 'Could not check the expression.';
    });
  };
  const applySuggestion = (item) => {
    if (!item) return;
    ta.value = ta.value.slice(0, item.start) + item.insert + ta.value.slice(item.end);
    const caret = item.start + item.insert.length;
    config.expression = ta.value;
    ta.focus();
    try { ta.setSelectionRange(caret, caret); } catch (error) { /* ignore */ }
    markDirty();
    renderFlow(false);
    schedulePreview(420);
    updateSuggestions();
    validate();
  };
  const updateSuggestions = () => {
    const caret = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
    const before = ta.value.slice(0, caret);
    let suggestions = [];
    const bracket = before.match(/\[([^\[\]]*)$/);
    if (bracket) {
      const token = bracket[1].toLowerCase();
      suggestions = columns.filter((column) => column.toLowerCase().includes(token)).slice(0, 8).map((column) => ({
        label: column, insert: `[${column}]`, start: caret - bracket[0].length, end: caret
      }));
    } else {
      const word = before.match(/([A-Za-z_][A-Za-z0-9_]*)$/);
      if (word && word[1].length >= 1) {
        const token = word[1].toLowerCase();
        const names = [];
        FUNCTIONS_HELP.forEach(([signature]) => {
          const name = signature.split('(')[0].trim();
          if (name && names.indexOf(name) < 0 && name.toLowerCase().startsWith(token)) names.push(name);
        });
        suggestions = names.slice(0, 6).map((name) => ({ label: `${name}(`, insert: `${name}(`, start: caret - word[1].length, end: caret }));
      }
    }
    currentSuggestions = suggestions;
    suggest.innerHTML = suggestions.map((item, i) => `<button type="button" class="expr-suggest-btn" data-expr-index="${i}" title="Insert ${esc(item.insert)}">${esc(item.label)}</button>`).join('');
    $$('.expr-suggest-btn', suggest).forEach((btn) => {
      btn.addEventListener('mousedown', (event) => { event.preventDefault(); applySuggestion(currentSuggestions[Number(btn.dataset.exprIndex)]); });
    });
  };
  ta.addEventListener('input', () => {
    updateSuggestions();
    if (timer) clearTimeout(timer);
    timer = setTimeout(validate, 300);
  });
  ta.addEventListener('keydown', (event) => {
    if (event.key === 'Tab' && currentSuggestions.length) { event.preventDefault(); applySuggestion(currentSuggestions[0]); }
    else if (event.key === 'Escape' && currentSuggestions.length) { event.stopPropagation(); currentSuggestions = []; suggest.innerHTML = ''; }
  });
  if (String(config.expression || '').trim()) validate();
}

/* --- New text, date, fill, rank, and running total steps --- */
function columnChecklistHtml(cls, columns, selected, emptyText) {
  if (!columns.length) return callout(emptyText || 'There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
  return `<div class="check-list">${columns.map((column) => `<div class="check-row ${selected.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk ${cls}" data-col="${esc(column)}" ${selected.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
}
function bindColumnChecklist(cls, columns, apply) {
  $$(`.${cls}`).forEach((checkbox) => {
    checkbox.addEventListener('change', () => {
      const checked = new Set($$(`.${cls}`).filter((el) => el.checked).map((el) => el.dataset.col));
      apply(columns.filter((column) => checked.has(column)));
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
  });
}

STEP_RENDERERS.date_math = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    const mode = config.mode || 'shift';
    config.mode = mode;
    config.unit = config.unit || 'days';
    let html = fieldHtml('Date column', columnSelectHtml('dateMathColumn', columns, config.column || '', { placeholder: 'Choose a date column…' }));
    html += fieldHtml('Operation', selectHtml('dateMathMode', [{ value: 'shift', label: 'Add or subtract time' }, { value: 'diff', label: 'Days between two dates' }], mode));
    if (mode === 'diff') {
      html += fieldHtml('Second date column', columnSelectHtml('dateMathOther', columns, config.other_column || '', { placeholder: 'Choose a column…' }), 'The result is the first date column minus this column, in whole days.');
      html += fieldHtml('Write result to', `<input id="dateMathTarget" class="text-input" value="${esc(config.target || '')}" placeholder="${esc(config.column ? `${config.column}_diff_days` : 'days_between')}" autocomplete="off" spellcheck="false">`, 'Leave blank to add a new column.');
    } else {
      html += fieldHtml('Unit', selectHtml('dateMathUnit', [{ value: 'days', label: 'Days' }, { value: 'weeks', label: 'Weeks' }, { value: 'months', label: 'Months' }, { value: 'years', label: 'Years' }], config.unit));
      html += fieldHtml('Amount', `<input id="dateMathAmount" class="text-input" type="number" step="1" value="${esc(config.amount ?? 0)}" autocomplete="off">`, 'Use a negative number to subtract time, such as <code>-7</code>.');
      html += fieldHtml('Write result to', `<input id="dateMathTarget" class="text-input" value="${esc(config.target || '')}" placeholder="${esc(config.column || 'Same column')}" autocomplete="off" spellcheck="false">`, 'Leave blank to replace the date column. Dates are written as yyyy-MM-dd.');
    }
    html += callout('Empty cells stay empty. A value that cannot be read as a date stops the step and shows the row number.', 'info');
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    const refresh = () => { markDirty(); renderInspector(); renderFlow(false); schedulePreview(80); };
    on('dateMathMode', 'change', (event) => { config.mode = event.target.value; if (config.mode === 'diff' && !config.other_column) config.other_column = columns.find((c) => c !== config.column) || columns[0] || ''; refresh(); });
    on('dateMathColumn', 'change', (event) => { config.column = event.target.value; if (config.mode === 'diff' && !config.other_column) config.other_column = columns.find((c) => c !== config.column) || ''; refresh(); });
    on('dateMathUnit', 'change', (event) => { config.unit = event.target.value; refresh(); });
    on('dateMathAmount', 'input', (event) => { config.amount = event.target.value; markDirty(); renderFlow(false); schedulePreview(380); });
    on('dateMathOther', 'change', (event) => { config.other_column = event.target.value; markDirty(); renderFlow(false); schedulePreview(80); });
    on('dateMathTarget', 'input', (event) => { config.target = event.target.value; markDirty(); renderFlow(false); schedulePreview(380); });
  }
};

STEP_RENDERERS.regex_extract = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    let html = fieldHtml('Text column', columnSelectHtml('regexColumn', columns, config.column || '', { placeholder: 'Choose a column…' }));
    html += fieldHtml('Pattern', `<input id="regexPattern" class="text-input" value="${esc(config.pattern || '')}" placeholder="([A-Z]{2})-\\d+" autocomplete="off" spellcheck="false">`, 'A regular expression. Use parentheses for the part you want to keep.');
    html += fieldHtml('Group', `<input id="regexGroup" class="text-input" type="number" min="0" step="1" value="${esc(config.group ?? 1)}" autocomplete="off">`, 'Use <code>0</code> for the whole match or <code>1</code> for the first group in parentheses.');
    html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="regexIgnoreCase" class="chk" ${config.ignore_case ? 'checked' : ''}><span>Ignore upper/lower case</span></label></div>`;
    html += fieldHtml('Write result to', `<input id="regexTarget" class="text-input" value="${esc(config.target || '')}" placeholder="${esc(config.column ? `${config.column}_match` : 'match')}" autocomplete="off" spellcheck="false">`, 'Leave blank to add a new column.');
    html += callout('Rows that do not match get an empty result. A bad pattern or group number stops the step with a clear message.', 'info');
    return html;
  },
  bind(step, index) {
    const config = step.config;
    on('regexColumn', 'change', (event) => { config.column = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(80); });
    on('regexPattern', 'input', (event) => { config.pattern = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('regexGroup', 'input', (event) => { const value = Number(event.target.value); config.group = Number.isInteger(value) && value >= 0 ? value : event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('regexIgnoreCase', 'change', (event) => { config.ignore_case = event.target.checked; markDirty(); schedulePreview(80); });
    on('regexTarget', 'input', (event) => { config.target = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
  }
};

STEP_RENDERERS.fill_empty = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.columns)) config.columns = [];
    const method = config.method || 'value';
    config.method = method;
    let html = `<div class="form-section-row"><span class="form-section-title">Columns to fill</span><span class="count-badge">${config.columns.length ? `${config.columns.length} selected` : 'All columns'}</span></div>`;
    html += columnChecklistHtml('fillempty-col-check', columns, config.columns, 'There are no input columns yet. Fix the previous step first.');
    html += '<p class="field-hint">Leave all unchecked to fill empty cells in every column.</p>';
    html += fieldHtml('Fill with', selectHtml('fillEmptyMethod', [{ value: 'value', label: 'A fixed value' }, { value: 'column', label: 'A value from another column' }, { value: 'forward', label: 'The last value above' }, { value: 'backward', label: 'The next value below' }], method));
    if (method === 'value') html += fieldHtml('Value', `<input id="fillEmptyValue" class="text-input" value="${esc(config.value ?? '')}" placeholder="Unknown" autocomplete="off" spellcheck="false">`);
    else if (method === 'column') html += fieldHtml('Source column', columnSelectHtml('fillEmptySource', columns, config.source_column || '', { placeholder: 'Choose a column…' }));
    html += callout('Empty values are empty text and null. Preview shows the filled rows before you run.', 'info');
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    bindColumnChecklist('fillempty-col-check', columns, (next) => { config.columns = next; });
    on('fillEmptyMethod', 'change', (event) => { config.method = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(80); });
    on('fillEmptyValue', 'input', (event) => { config.value = event.target.value; markDirty(); renderFlow(false); schedulePreview(380); });
    on('fillEmptySource', 'change', (event) => { config.source_column = event.target.value; markDirty(); renderFlow(false); schedulePreview(80); });
  }
};

STEP_RENDERERS.rank = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.group_by)) config.group_by = [];
    const mode = config.mode || 'row_number';
    config.mode = mode;
    let html = fieldHtml('Method', selectHtml('rankMode', [{ value: 'row_number', label: 'Row number (1, 2, 3, …)' }, { value: 'rank', label: 'Rank (ties share a number, then skip)' }, { value: 'dense_rank', label: 'Dense rank (ties share a number, no skips)' }], mode));
    html += fieldHtml('Rank by column', columnSelectHtml('rankColumn', columns, config.column || '', { placeholder: mode === 'row_number' ? 'No column (keep current row order)' : 'Choose a column…' }), mode === 'row_number' ? 'Leave blank to number rows in their current order.' : 'Rows are compared by this column.');
    html += fieldHtml('Direction', selectHtml('rankDirection', [{ value: 'desc', label: 'Highest value is first' }, { value: 'asc', label: 'Lowest value is first' }], config.direction || 'desc'));
    html += fieldHtml('Write result to', `<input id="rankTarget" class="text-input" value="${esc(config.target || 'rank')}" placeholder="rank" autocomplete="off" spellcheck="false">`);
    html += `<div class="form-section-row"><span class="form-section-title">Groups (optional)</span><span class="count-badge">${config.group_by.length ? `${config.group_by.length} selected` : 'Whole table'}</span></div>`;
    html += columnChecklistHtml('rank-group-check', columns, config.group_by, 'No input columns yet.');
    html += '<p class="field-hint">Uncheck every column to rank the whole table. Rows stay in their original order; empty values sort last.</p>';
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    bindColumnChecklist('rank-group-check', columns, (next) => { config.group_by = next; });
    on('rankMode', 'change', (event) => { config.mode = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(80); });
    on('rankColumn', 'change', (event) => { config.column = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(80); });
    on('rankDirection', 'change', (event) => { config.direction = event.target.value; markDirty(); renderFlow(false); schedulePreview(80); });
    on('rankTarget', 'input', (event) => { config.target = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
  }
};

STEP_RENDERERS.running_total = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.group_by)) config.group_by = [];
    let html = fieldHtml('Number column', columnSelectHtml('runningColumn', columns, config.column || '', { placeholder: 'Choose a column…' }), 'Empty and non-number values count as zero.');
    html += fieldHtml('Write result to', `<input id="runningTarget" class="text-input" value="${esc(config.target || '')}" placeholder="${esc(config.column ? `${config.column}_running` : 'running_total')}" autocomplete="off" spellcheck="false">`, 'Leave blank to add a new column.');
    html += `<div class="form-section-row"><span class="form-section-title">Reset for each group (optional)</span><span class="count-badge">${config.group_by.length ? `${config.group_by.length} selected` : 'Whole table'}</span></div>`;
    html += columnChecklistHtml('running-group-check', columns, config.group_by, 'No input columns yet.');
    html += '<p class="field-hint">The total runs down the rows in their current order. Checked columns start a new total when their values change.</p>';
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    bindColumnChecklist('running-group-check', columns, (next) => { config.group_by = next; });
    on('runningColumn', 'change', (event) => { config.column = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(80); });
    on('runningTarget', 'input', (event) => { config.target = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
  }
};

STEP_RENDERERS.clean_text = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.columns)) config.columns = [];
    const caseMode = config.case || 'none';
    let html = `<div class="form-section-row"><span class="form-section-title">Columns to clean</span><span class="count-badge">${config.columns.length ? `${config.columns.length} selected` : 'All text columns'}</span></div>`;
    html += columnChecklistHtml('cleantext-col-check', columns, config.columns, 'There are no input columns yet. Fix the previous step first.');
    html += '<p class="field-hint">Leave all unchecked to clean every text value. Numbers and dates stay as they are.</p>';
    html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="cleanTrim" class="chk" ${config.trim !== false ? 'checked' : ''}><span>Remove spaces at both ends</span></label><label class="check-line" style="margin-top:8px"><input type="checkbox" id="cleanSpaces" class="chk" ${config.collapse_spaces ? 'checked' : ''}><span>Replace repeated spaces with one space</span></label></div>`;
    html += fieldHtml('Change case', selectHtml('cleanCase', [{ value: 'none', label: 'Keep upper/lower case' }, { value: 'lower', label: 'lower case' }, { value: 'upper', label: 'UPPER CASE' }, { value: 'title', label: 'Title Case' }], caseMode));
    html += fieldHtml('Find text (optional)', `<input id="cleanFind" class="text-input" value="${esc(config.find || '')}" placeholder="Old text" autocomplete="off" spellcheck="false">`);
    html += fieldHtml('Replace with', `<input id="cleanReplace" class="text-input" value="${esc(config.replace || '')}" placeholder="New text" autocomplete="off" spellcheck="false">`, 'Leave Find text blank to skip the replace.');
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    bindColumnChecklist('cleantext-col-check', columns, (next) => { config.columns = next; });
    on('cleanTrim', 'change', (event) => { config.trim = event.target.checked; markDirty(); schedulePreview(80); });
    on('cleanSpaces', 'change', (event) => { config.collapse_spaces = event.target.checked; markDirty(); schedulePreview(80); });
    on('cleanCase', 'change', (event) => { config.case = event.target.value; markDirty(); renderFlow(false); schedulePreview(80); });
    on('cleanFind', 'input', (event) => { config.find = event.target.value; markDirty(); schedulePreview(380); });
    on('cleanReplace', 'input', (event) => { config.replace = event.target.value; markDirty(); schedulePreview(380); });
  }
};

async function browseForExport(step) {
  const config = step.config;
  const format = config.format || 'csv';
  const extMap = { csv: ['.csv'], tsv: ['.tsv'], json: ['.json'], parquet: ['.parquet'], xlsx: ['.xlsx'], auto: ['.csv', '.tsv', '.json', '.parquet', '.xlsx'] };
  const defaultExt = { csv: '.csv', tsv: '.tsv', json: '.json', parquet: '.parquet', xlsx: '.xlsx', auto: '.csv' }[format] || '.csv';
  const current = config.path || '';
  const defaultName = current ? basename(current) : `${slugify(state.project.name)}${defaultExt}`;
  const picked = await openFileBrowser({
    mode: 'save', title: 'Choose export destination', exts: extMap[format] || ['.csv'], defaultName,
    startDir: browserStartDir(current, state.projectDir), baseDir: null
  });
  if (!picked) return;
  const target = state.project.steps.find((item) => item.id === step.id);
  if (!target) return;
  target.config.path = picked;
  markDirty();
  renderFlow(false);
  renderInspector();
  schedulePreview(50);
}

/* --- Sort rows --- */
STEP_RENDERERS.sort = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.keys)) config.keys = [];
    let html = `<div class="form-section-row"><span class="form-section-title">Sort keys</span><span class="count-badge">${config.keys.length}</span></div>`;
    if (!config.keys.length) html += callout('Add a sort key to choose how rows are ordered.', 'info');
    config.keys.forEach((key, i) => {
      html += `<div class="rule-card sort-card">
        <div class="rule-top"><span class="rule-num">${i + 1}</span><div class="rule-grow">${columnSelectHtml(`sortCol${i}`, columns, key.column, { placeholder: 'Choose a column…' })}</div>
          <div class="sort-arrows"><button type="button" class="icon-btn tiny" data-action="move-sort-key" data-index="${i}" data-dir="-1" ${i === 0 ? 'disabled' : ''} title="Move up">${icon('arrowUp', 13)}</button><button type="button" class="icon-btn tiny" data-action="move-sort-key" data-index="${i}" data-dir="1" ${i === config.keys.length - 1 ? 'disabled' : ''} title="Move down">${icon('arrowDown', 13)}</button></div>
          <button type="button" class="icon-btn tiny subtle danger-hover" data-action="remove-sort-key" data-index="${i}" title="Remove sort key">${icon('x', 14)}</button></div>
        <div class="rule-bottom">${selectHtml(`sortDir${i}`, [{ value: 'asc', label: 'Ascending (A → Z, 0 → 9)' }, { value: 'desc', label: 'Descending (Z → A, 9 → 0)' }], key.direction || 'asc')}</div>
      </div>`;
    });
    html += `<button type="button" class="btn btn-dashed" data-action="add-sort-key" ${columns.length ? '' : 'disabled'}>${icon('plus', 15)} Add sort key</button>`;
    html += `<p class="field-hint">Keys are applied in order from top to bottom. Empty values always stay at the bottom.</p>`;
    if (!columns.length) html += `<div style="margin-top:10px">${callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert')}</div>`;
    return html;
  },
  bind(step) {
    const config = step.config;
    (config.keys || []).forEach((key, i) => {
      on(`sortCol${i}`, 'change', (event) => { key.column = event.target.value; markDirty(); renderFlow(false); schedulePreview(90); });
      on(`sortDir${i}`, 'change', (event) => { key.direction = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
    });
  }
};

/* --- Summarize rows --- */
STEP_RENDERERS.aggregate = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.group_by)) config.group_by = [];
    if (!Array.isArray(config.aggregations)) config.aggregations = [];
    const groupBy = config.group_by;
    const aggs = config.aggregations;
    let html = `<div class="form-section-row"><span class="form-section-title">Group by</span><span class="count-badge">${groupBy.length ? `${groupBy.length} selected` : 'Whole table'}</span></div>`;
    if (columns.length) {
      html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${groupBy.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk agg-group-check" data-col="${esc(column)}" ${groupBy.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div><p class="field-hint">Leave all unchecked to summarize the whole table.</p>`;
    } else {
      html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
    }
    const staleGroups = groupBy.filter((name) => !columns.includes(name));
    if (staleGroups.length) html += `<div style="margin-top:8px">${callout(`Grouping columns not in the current data: ${staleGroups.map((name) => `“${esc(name)}”`).join(', ')}. Uncheck and check a column to reset the list.`, 'warn', 'alert')}</div>`;
    html += `<div class="form-section-row" style="margin-top:14px"><span class="form-section-title">Summaries</span><span class="count-badge">${aggs.length}</span></div>`;
    if (!aggs.length) html += callout('Add at least one summary to calculate.', 'info');
    aggs.forEach((agg, i) => {
      const op = agg.op || 'sum';
      html += `<div class="rule-card">
        <div class="rule-top"><span class="rule-num">${i + 1}</span><div class="rule-grow">${columnSelectHtml(`aggCol${i}`, columns, agg.column, { allowStar: true, placeholder: 'Choose a column…' })}</div><button type="button" class="icon-btn tiny subtle danger-hover" data-action="remove-aggregation" data-index="${i}" title="Remove summary">${icon('x', 14)}</button></div>
        <div class="rule-bottom">${selectHtml(`aggOp${i}`, AGG_OP_ITEMS, op)}<input id="aggAs${i}" class="text-input" value="${esc(agg.as || '')}" placeholder="Output column" autocomplete="off" spellcheck="false" title="Output column name"></div>
      </div>`;
    });
    html += `<button type="button" class="btn btn-dashed" data-action="add-aggregation" ${columns.length ? '' : 'disabled'}>${icon('plus', 15)} Add summary</button>`;
    html += `<p class="field-hint">Count (*) counts every row. Sum and average skip empty values. First and last skip empties too.</p>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    $$('.agg-group-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.agg-group-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.group_by = columns.filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
    (config.aggregations || []).forEach((agg, i) => {
      on(`aggCol${i}`, 'change', (event) => {
        const oldDefault = aggDefaultName(agg.column, agg.op || 'sum');
        const column = event.target.value;
        let op = agg.op || 'sum';
        if (column === '*' && op !== 'count') op = 'count';
        agg.column = column;
        agg.op = op;
        if (!agg.as || agg.as === oldDefault) agg.as = aggDefaultName(column, op);
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
      on(`aggOp${i}`, 'change', (event) => {
        const oldDefault = aggDefaultName(agg.column, agg.op || 'sum');
        const op = event.target.value;
        if (agg.column === '*' && op !== 'count') agg.column = columns[0] || '';
        agg.op = op;
        if (!agg.as || agg.as === oldDefault) agg.as = aggDefaultName(agg.column, op);
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
      on(`aggAs${i}`, 'input', (event) => { agg.as = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    });
  }
};

/* --- Join two tables --- */
STEP_RENDERERS.join = {
  render(step, index) {
    const config = step.config;
    const earlier = state.project.steps.slice(0, index);
    const leftColumns = inputColumnsAt(index);
    const rightId = config.right_step || '';
    const rightStep = earlier.find((item) => item.id === rightId);
    const rightColumns = rightStep ? columnsForStep(rightStep.id) : [];
    const previousId = index > 0 ? state.project.steps[index - 1].id : null;
    let html = '';
    if (!earlier.length) {
      html += callout('This is the first step. Add another step above it before you join tables.', 'warn', 'alert');
    } else {
      const rightItems = [{ value: '', label: 'Choose an earlier step…' }].concat(earlier.map((item, i) => ({
        value: item.id, label: `${i + 1}. ${item.name || metaFor(item.type).label}${item.id === previousId ? ' (previous step)' : ''}`
      })));
      if (rightId && !earlier.some((item) => item.id === rightId)) rightItems.push({ value: rightId, label: `${rightId} (not available)` });
      html += fieldHtml('Join with', selectHtml('joinRight', rightItems, rightId), 'The previous step is the left table. This step is the right table.');
    }
    html += fieldHtml('Join type', selectHtml('joinHow', JOIN_TYPE_ITEMS, config.how || 'left'));
    if (rightStep && !rightColumns.length) {
      const rightResult = state.resultMap[rightStep.id];
      html += callout(rightResult && rightResult.status === 'error'
        ? `“${esc(rightStep.name)}” has an error, so its columns are not available yet. Fix that step first.`
        : `The columns for “${esc(rightStep.name)}” are not available yet.`, 'warn', 'alert');
    }
    const leftOn = Array.isArray(config.left_on) ? config.left_on : [];
    const rightOn = Array.isArray(config.right_on) ? config.right_on : [];
    html += `<div class="form-section-row"><span class="form-section-title">Match rows where</span><span class="count-badge">${leftOn.length}</span></div>`;
    if (!leftOn.length) html += callout('Add at least one key pair to match rows.', 'info');
    leftOn.forEach((leftCol, i) => {
      const rightCol = rightOn[i] ?? '';
      html += `<div class="rule-card">
        <div class="rule-top"><span class="rule-num">${i + 1}</span><span class="rule-grow" style="color:#667085;font-size:11.5px;font-weight:600">Key pair ${i + 1}</span><button type="button" class="icon-btn tiny subtle danger-hover" data-action="remove-join-key" data-index="${i}" title="Remove key pair">${icon('x', 14)}</button></div>
        <div class="key-pair">
          <div class="key-field"><span class="key-caption">Previous step</span>${columnSelectHtml(`joinLeft${i}`, leftColumns, leftCol, { placeholder: 'Column…' })}</div>
          <span class="key-eq">=</span>
          <div class="key-field"><span class="key-caption" title="${esc(rightStep ? rightStep.name : 'Other step')}">${esc(rightStep ? rightStep.name : 'Other step')}</span>${columnSelectHtml(`joinRightKey${i}`, rightColumns, rightCol, { placeholder: 'Column…' })}</div>
        </div>
      </div>`;
    });
    const canAddKey = leftColumns.length > 0 && rightColumns.length > 0;
    html += `<button type="button" class="btn btn-dashed" data-action="add-join-key" ${canAddKey ? '' : 'disabled'}>${icon('plus', 15)} Add key pair</button>`;
    html += fieldHtml('Duplicate column suffix', `<input id="joinSuffix" class="text-input" value="${esc(config.suffix ?? '_right')}" placeholder="_right" autocomplete="off" spellcheck="false">`, 'If a right column has the same name as a left column, this ending is added. Join keys with the same name are shown once.');
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const leftColumns = inputColumnsAt(index);
    on('joinRight', 'change', (event) => {
      config.right_step = event.target.value;
      ensureJoinKeys(config, leftColumns, columnsForStep(config.right_step));
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('joinHow', 'change', (event) => { config.how = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
    on('joinSuffix', 'input', (event) => { config.suffix = event.target.value; markDirty(); schedulePreview(420); });
    (config.left_on || []).forEach((_, i) => {
      on(`joinLeft${i}`, 'change', (event) => { config.left_on[i] = event.target.value; markDirty(); renderFlow(false); schedulePreview(80); });
      on(`joinRightKey${i}`, 'change', (event) => { config.right_on[i] = event.target.value; markDirty(); renderFlow(false); schedulePreview(80); });
    });
  }
};

function ensureJoinKeys(config, leftColumns, rightColumns) {
  if (!Array.isArray(config.left_on)) config.left_on = [];
  if (!Array.isArray(config.right_on)) config.right_on = [];
  const kept = [];
  for (let i = 0; i < config.left_on.length; i += 1) {
    const left = config.left_on[i];
    const right = config.right_on[i];
    if (leftColumns.includes(left) && rightColumns.includes(right)) kept.push([left, right]);
  }
  if (kept.length) {
    config.left_on = kept.map((pair) => pair[0]);
    config.right_on = kept.map((pair) => pair[1]);
    return;
  }
  const common = leftColumns.find((column) => rightColumns.includes(column));
  if (common) {
    config.left_on = [common];
    config.right_on = [common];
  } else if (leftColumns.length && rightColumns.length) {
    config.left_on = [leftColumns[0]];
    config.right_on = [rightColumns[0]];
  } else {
    config.left_on = [];
    config.right_on = [];
  }
}

/* --- Append rows --- */
STEP_RENDERERS.union = {
  render(step, index) {
    const config = step.config;
    const earlier = state.project.steps.slice(0, index);
    let html = '';
    if (!earlier.length) {
      html += callout('This is the first step. Add another step above it to append its rows.', 'warn', 'alert');
    } else {
      const otherId = config.other_step || '';
      const items = [{ value: '', label: 'Choose an earlier step…' }].concat(earlier.map((item, i) => ({ value: item.id, label: `${i + 1}. ${item.name || metaFor(item.type).label}` })));
      if (otherId && !earlier.some((item) => item.id === otherId)) items.push({ value: otherId, label: `${otherId} (not available)` });
      html += fieldHtml('Append rows from', selectHtml('unionOther', items, otherId), 'Those rows are added below the rows from the previous step.');
    }
    html += fieldHtml('Line up columns', selectHtml('unionStrategy', [
      { value: 'by_name', label: 'Match columns by name' }, { value: 'by_position', label: 'Match columns by position' }
    ], config.strategy || 'by_name'), (config.strategy || 'by_name') === 'by_position'
      ? 'Both steps must have the same number of columns. Values are placed in column order.'
      : 'Missing columns in the other step become empty. Extra columns in the other step are ignored.');
    html += `<div class="form-tip">${icon('info', 15)}<span>The previous step decides the output columns and their order.</span></div>`;
    return html;
  },
  bind(step) {
    const config = step.config;
    on('unionOther', 'change', (event) => { config.other_step = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
    on('unionStrategy', 'change', (event) => { config.strategy = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(70); });
  }
};

/* --- Plugin step --- */
STEP_RENDERERS.plugin = {
  render(step) {
    const config = step.config;
    if (typeof config.params !== 'object' || config.params === null || Array.isArray(config.params)) config.params = {};
    const entries = Object.entries(config.params);
    let html = fieldHtml('Python file', `<div class="input-group"><input id="pluginPath" class="text-input" value="${esc(config.path || '')}" placeholder="plugins/my_step.py" autocomplete="off" spellcheck="false"><button type="button" class="btn btn-secondary btn-compact" id="pluginBrowse">${icon('folder', 15)} Browse</button></div>`, 'A relative path uses the project folder. The file must define <code>transform(table, params)</code> and return a Table, a dict with columns and rows, or a (columns, rows) pair.');
    html += fieldHtml('Function name', `<input id="pluginFunction" class="text-input" value="${esc(config.function || 'transform')}" placeholder="transform" autocomplete="off" spellcheck="false">`, 'Optional. The default is <code>transform</code>.');
    html += `<div class="form-section-row"><span class="form-section-title">Parameters</span><span class="count-badge">${entries.length}</span></div>`;
    if (!entries.length) html += '<p class="field-hint" style="margin:0 0 8px">No parameters yet. Each row is passed to the plugin as text in the params dict.</p>';
    entries.forEach(([key, value]) => {
      html += `<div class="api-kv-row"><input class="text-input" data-plugin-param-key="${esc(key)}" value="${esc(key)}" placeholder="name" aria-label="Plugin parameter name" autocomplete="off" spellcheck="false"><input class="text-input" data-plugin-param-value="${esc(key)}" value="${esc(value ?? '')}" placeholder="value" aria-label="Plugin parameter value" autocomplete="off" spellcheck="false"><button type="button" class="icon-btn tiny subtle danger-hover" data-action="plugin-remove-param" data-key="${esc(key)}" title="Remove parameter" aria-label="Remove parameter">${icon('x', 14)}</button></div>`;
    });
    html += `<button type="button" class="btn btn-dashed" data-action="plugin-add-param">${icon('plus', 15)} Add parameter</button>`;
    html += `<div class="form-tip" style="margin-top:10px">${icon('info', 15)}<span>Plugin files run with the same permissions as PyMorph Studio. Only use plugin files that you trust. The previous step is always passed to the plugin as its input table.</span></div>`;
    return html;
  },
  bind(step) {
    const config = step.config;
    if (typeof config.params !== 'object' || config.params === null || Array.isArray(config.params)) config.params = {};
    on('pluginPath', 'input', (event) => { config.path = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('pluginFunction', 'input', (event) => { config.function = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('pluginBrowse', 'click', async () => {
      const picked = await openFileBrowser({ mode: 'file', title: 'Choose a Python plugin file', exts: ['.py'], startDir: state.projectDir || state.paths.root || '', baseDir: state.path ? state.projectDir : null, allowUpload: false });
      if (!picked) return;
      config.path = picked;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    $$('[data-plugin-param-key], [data-plugin-param-value]').forEach((input) => input.addEventListener('input', () => {
      const next = {};
      $$('.api-kv-row').forEach((row) => {
        const keyEl = row.querySelector('[data-plugin-param-key]');
        const valueEl = row.querySelector('[data-plugin-param-value]');
        if (!keyEl) return;
        const key = String(keyEl.value || '').trim();
        if (!key) return;
        next[key] = valueEl ? String(valueEl.value || '') : '';
      });
      config.params = next;
      markDirty();
      renderFlow(false);
      schedulePreview(520);
    }));
  }
};

/* --- Remove duplicates --- */
STEP_RENDERERS.dedupe = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.subset)) config.subset = [];
    const subset = config.subset;
    const match = config.match === 'fuzzy' ? 'fuzzy' : 'exact';
    if (match === 'fuzzy' && !Array.isArray(config.subset) && config.column) config.subset = [config.column];
    let html = fieldHtml('Match', selectHtml('dedupeMatch', [{ value: 'exact', label: 'Exact values' }, { value: 'fuzzy', label: 'Similar text (fuzzy)' }], match));
    if (match === 'fuzzy') {
      html += `<div class="field-row">${fieldHtml('Similarity threshold', `<input id="dedupeThreshold" class="text-input" type="number" min="0" max="1" step="0.01" value="${esc(config.threshold ?? 0.85)}" autocomplete="off">`, '0 to 1. Higher values need closer text; 0.85 is a good start.')}${fieldHtml('Keep', selectHtml('dedupeKeep', [{ value: 'first', label: 'First occurrence' }, { value: 'last', label: 'Last occurrence' }], config.keep || 'first'))}</div>`;
      html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="dedupeNormalize" class="chk" ${config.normalize !== false ? 'checked' : ''}><span>Ignore case and extra spaces when comparing</span></label></div>`;
      html += callout('Fuzzy matching compares the selected text columns. Each row is grouped with the first kept row whose text is at least this similar.', 'info');
    } else {
      html += fieldHtml('Keep', selectHtml('dedupeKeep', [{ value: 'first', label: 'First occurrence' }, { value: 'last', label: 'Last occurrence' }], config.keep || 'first'));
    }
    html += `<div class="form-section-row"><span class="form-section-title">Compare these columns</span><span class="count-badge">${subset.length ? `${subset.length} selected` : (match === 'fuzzy' ? 'All text columns' : 'All columns')}</span></div>`;
    if (!columns.length) html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
    if (columns.length) {
      html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${subset.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk dedupe-col-check" data-col="${esc(column)}" ${subset.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      html += match === 'fuzzy' ? '<p class="field-hint">Leave all unchecked to compare all text columns. Check columns to compare only those values.</p>' : '<p class="field-hint">Leave all unchecked to compare complete rows. Checked columns are kept in the order of the data.</p>';
    }
    const stale = subset.filter((name) => !columns.includes(name));
    if (stale.length) html += `<div style="margin-top:8px">${callout(`These checked columns are not in the current data: ${stale.map((name) => `“${esc(name)}”`).join(', ')}.`, 'warn', 'alert')}</div>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    on('dedupeMatch', 'change', (event) => {
      config.match = event.target.value;
      if (config.match === 'fuzzy') {
        if (config.threshold == null) config.threshold = 0.85;
        if (config.normalize == null) config.normalize = true;
      }
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('dedupeThreshold', 'input', (event) => {
      const raw = event.target.value.trim();
      const value = Number(raw);
      config.threshold = raw === '' ? 0.85 : (Number.isFinite(value) ? value : raw);
      markDirty();
      renderFlow(false);
      schedulePreview(420);
    });
    on('dedupeNormalize', 'change', (event) => { config.normalize = event.target.checked; markDirty(); schedulePreview(70); });
    on('dedupeKeep', 'change', (event) => { config.keep = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
    $$('.dedupe-col-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.dedupe-col-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.subset = columns.filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
  }
};

/* --- Pivot columns --- */
STEP_RENDERERS.pivot = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.row_keys)) config.row_keys = [];
    const rowKeys = config.row_keys;
    let html = `<div class="form-section-row"><span class="form-section-title">Keep these columns as rows</span><span class="count-badge">${rowKeys.length ? `${rowKeys.length} selected` : 'None'}</span></div>`;
    if (!columns.length) {
      html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
    } else {
      html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${rowKeys.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk pivot-row-check" data-col="${esc(column)}" ${rowKeys.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      html += '<p class="field-hint">Leave all unchecked to pivot the whole table into one row.</p>';
    }
    html += fieldHtml('Column where values become new columns', columnSelectHtml('pivotColumn', columns, config.column || '', { placeholder: 'Choose a column…' }), 'Each distinct value in this column becomes a new column.');
    html += fieldHtml('Column with the values to fill', columnSelectHtml('pivotValue', columns, config.value_column || '', { placeholder: 'Choose a column…' }));
    html += fieldHtml('Summarize repeats with', selectHtml('pivotAgg', AGG_OP_ITEMS, config.agg || 'sum'), 'Used when more than one row lands in the same new cell.');
    html += `<div class="form-tip">${icon('info', 15)}<span>Empty cells stay empty. A column with more than 500 distinct values cannot be used here.</span></div>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    $$('.pivot-row-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.pivot-row-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.row_keys = columns.filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
    on('pivotColumn', 'change', (event) => { config.column = event.target.value; markDirty(); renderFlow(false); schedulePreview(90); });
    on('pivotValue', 'change', (event) => { config.value_column = event.target.value; markDirty(); renderFlow(false); schedulePreview(90); });
    on('pivotAgg', 'change', (event) => { config.agg = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
  }
};

/* --- Unpivot columns --- */
STEP_RENDERERS.unpivot = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.keep)) config.keep = [];
    if (!Array.isArray(config.value_columns)) config.value_columns = [];
    const keep = config.keep;
    const valueCols = config.value_columns;
    let html = '';
    if (!columns.length) {
      html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
    } else {
      html += `<div class="form-section-row"><span class="form-section-title">Keep these columns</span><span class="count-badge">${keep.length ? `${keep.length} selected` : 'None'}</span></div>`;
      html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${keep.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk unpivot-keep-check" data-col="${esc(column)}" ${keep.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      html += '<p class="field-hint">Kept columns stay as they are. Each scanned row is repeated once for every column you unpivot below.</p>';
      html += `<div class="form-section-row" style="margin-top:14px"><span class="form-section-title">Columns to unpivot</span><span class="count-badge">${valueCols.length ? `${valueCols.length} selected` : 'None'}</span></div>`;
      html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${valueCols.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk unpivot-value-check" data-col="${esc(column)}" ${valueCols.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      const overlap = valueCols.filter((name) => keep.includes(name));
      if (overlap.length) html += `<div style="margin-top:8px">${callout(`These columns are in both lists: ${overlap.map((name) => `“${esc(name)}”`).join(', ')}. Uncheck each column in one list.`, 'warn', 'alert')}</div>`;
    }
    html += fieldHtml('Name for the column of old column names', `<input id="unpivotVarName" class="text-input" value="${esc(config.variable_name ?? 'variable')}" placeholder="variable" autocomplete="off" spellcheck="false">`);
    html += fieldHtml('Name for the column of values', `<input id="unpivotValName" class="text-input" value="${esc(config.value_name ?? 'value')}" placeholder="value" autocomplete="off" spellcheck="false">`);
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    $$('.unpivot-keep-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.unpivot-keep-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.keep = columns.filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
    $$('.unpivot-value-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.unpivot-value-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.value_columns = columns.filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
    on('unpivotVarName', 'input', (event) => { config.variable_name = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('unpivotValName', 'input', (event) => { config.value_name = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
  }
};

/* --- Split column --- */
STEP_RENDERERS.split = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    let html = fieldHtml('Column to split', columnSelectHtml('splitColumn', columns, config.column || '', { placeholder: 'Choose a column…' }), 'The original column is replaced by the new parts unless you keep it.');
    html += fieldHtml('Delimiter', `<input id="splitDelimiter" class="text-input" value="${esc(config.delimiter ?? ',')}" placeholder="," autocomplete="off" spellcheck="false">`, 'One or more characters. Use <code>,</code> for lists, <code>;</code>, <code>|</code>, or type <code>\\t</code> for a tab.');
    html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="splitKeep" class="chk" ${config.keep_original ? 'checked' : ''}><span>Keep the original column</span></label><label class="check-line" style="margin-top:8px"><input type="checkbox" id="splitTrim" class="chk" ${config.trim !== false ? 'checked' : ''}><span>Remove spaces around each part</span></label></div>`;
    html += `<div class="form-tip">${icon('info', 15)}<span>New columns are named <code>${esc(config.column || 'column')}_1</code>, <code>${esc(config.column || 'column')}_2</code>, and so on. Empty parts stay empty.</span></div>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    on('splitColumn', 'change', (event) => {
      config.column = event.target.value;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(90);
    });
    on('splitDelimiter', 'input', (event) => { config.delimiter = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('splitKeep', 'change', (event) => { config.keep_original = event.target.checked; markDirty(); renderFlow(false); schedulePreview(70); });
    on('splitTrim', 'change', (event) => { config.trim = event.target.checked; markDirty(); renderFlow(false); schedulePreview(70); });
  }
};

/* --- Merge columns --- */
STEP_RENDERERS.merge = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.columns)) config.columns = [];
    const chosen = config.columns;
    let html = `<div class="form-section-row"><span class="form-section-title">Columns to merge (in table order)</span><span class="count-badge">${chosen.length ? `${chosen.length} selected` : 'None'}</span></div>`;
    if (!columns.length) {
      html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
    } else {
      html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${chosen.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk merge-col-check" data-col="${esc(column)}" ${chosen.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      html += '<p class="field-hint">Values are joined in the order the columns appear in the table. Empty values are skipped.</p>';
      const stale = chosen.filter((name) => !columns.includes(name));
      if (stale.length) html += `<div style="margin-top:8px">${callout(`These selected columns are not in the current data: ${stale.map((name) => `“${esc(name)}”`).join(', ')}.`, 'warn', 'alert')}</div>`;
    }
    html += fieldHtml('Separator', `<input id="mergeSeparator" class="text-input" value="${esc(config.separator ?? ' ')}" placeholder="Space" autocomplete="off" spellcheck="false">`, 'Text placed between values. Clear it to join values with nothing between them.');
    html += fieldHtml('Merged column name', `<input id="mergeTarget" class="text-input" value="${esc(config.target || '')}" placeholder="full_name" autocomplete="off" spellcheck="false">`, 'If this column already exists it is replaced. Otherwise a new column is added.');
    html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="mergeKeep" class="chk" ${config.keep_original ? 'checked' : ''}><span>Keep the original columns</span></label><p class="field-hint">When this is off, the merged columns are replaced by the new merged column.</p></div>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    $$('.merge-col-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.merge-col-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.columns = columns.filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
    on('mergeSeparator', 'input', (event) => { config.separator = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('mergeTarget', 'input', (event) => { config.target = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('mergeKeep', 'change', (event) => { config.keep_original = event.target.checked; markDirty(); renderFlow(false); schedulePreview(70); });
  }
};

/* --- Format dates --- */
STEP_RENDERERS.date = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    let html = fieldHtml('Date column', columnSelectHtml('dateColumn', columns, config.column || '', { placeholder: 'Choose a column…' }));
    html += fieldHtml('Input format', `<input id="dateInputFormat" class="text-input" value="${esc(config.input_format || '')}" placeholder="Detect automatically" autocomplete="off" spellcheck="false">`, 'Leave blank to detect common formats. Tokens: <code>yyyy</code>, <code>yy</code>, <code>MM</code>, <code>dd</code>, <code>HH</code>, <code>mm</code>, <code>ss</code>.');
    html += fieldHtml('Output format', `<input id="dateOutputFormat" class="text-input" value="${esc(config.output_format ?? 'yyyy-MM-dd')}" placeholder="yyyy-MM-dd" autocomplete="off" spellcheck="false">`, 'For example <code>yyyy-MM-dd</code>, <code>dd/MM/yyyy</code>, or <code>yyyy-MM-dd HH:mm:ss</code>.');
    html += fieldHtml('Write result to', `<input id="dateTarget" class="text-input" value="${esc(config.target || '')}" placeholder="${esc(config.column || 'Same column')}" autocomplete="off" spellcheck="false">`, 'Leave blank to replace the date column. Type a new name to add a column.');
    html += `<div class="form-tip">${icon('info', 15)}<span>Empty cells stay empty. A value that cannot be read as a date stops the step and shows the row number.</span></div>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    on('dateColumn', 'change', (event) => {
      config.column = event.target.value;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(90);
    });
    on('dateInputFormat', 'input', (event) => { config.input_format = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('dateOutputFormat', 'input', (event) => { config.output_format = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('dateTarget', 'input', (event) => { config.target = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
  }
};

/* --- Top N rows --- */
STEP_RENDERERS.top_n = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.group_by)) config.group_by = [];
    const groups = config.group_by;
    let html = fieldHtml('Rows to keep', `<input id="topNCount" class="text-input" type="number" min="1" step="1" value="${esc(config.count ?? 10)}" autocomplete="off">`, 'A whole number of 1 or more, kept for each group.');
    html += fieldHtml('Rank by column', columnSelectHtml('topNColumn', columns, config.column || '', { placeholder: 'Choose a column…' }));
    html += fieldHtml('Direction', selectHtml('topNDirection', [{ value: 'desc', label: 'Top — highest values first' }, { value: 'asc', label: 'Bottom — lowest values first' }], config.direction || 'desc'));
    html += `<div class="form-section-row"><span class="form-section-title">Groups (optional)</span><span class="count-badge">${groups.length ? `${groups.length} selected` : 'Whole table'}</span></div>`;
    if (!columns.length) {
      html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
    } else {
      html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${groups.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk topn-group-check" data-col="${esc(column)}" ${groups.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      html += '<p class="field-hint">Leave all unchecked to keep the top rows of the whole table. Kept rows stay in their original order.</p>';
    }
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    on('topNCount', 'input', (event) => { config.count = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    on('topNColumn', 'change', (event) => { config.column = event.target.value; markDirty(); renderFlow(false); schedulePreview(90); });
    on('topNDirection', 'change', (event) => { config.direction = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
    $$('.topn-group-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.topn-group-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.group_by = columns.filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
  }
};

/* --- Check data --- */
const CHECK_TYPE_ITEMS = [
  { value: 'row_count', label: 'Row count' },
  { value: 'no_empty', label: 'No empty values' },
  { value: 'unique', label: 'Unique values' },
  { value: 'allowed', label: 'Allowed values only' },
  { value: 'regex', label: 'Values match a pattern' },
  { value: 'reference', label: 'Values exist in another step' }
];
const CHECK_OP_ITEMS = [
  { value: 'gte', label: 'is at least' },
  { value: 'gt', label: 'is more than' },
  { value: 'lte', label: 'is at most' },
  { value: 'lt', label: 'is fewer than' },
  { value: 'eq', label: 'is exactly' }
];

STEP_RENDERERS.check = {
  render(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.checks)) config.checks = [];
    let html = callout('Checks run during preview and Run. If any rule fails, this step stops and the steps after it do not run. Add the check before export steps so exports are blocked.', 'info');
    if (!config.checks.length) html += callout('No check rules yet. Add a rule to validate the data before exports.', 'warn', 'alert');
    config.checks.forEach((rule, ruleIndex) => {
      const type = rule.type || 'row_count';
      let card = `<div class="check-rule-head"><span class="check-rule-num">RULE ${ruleIndex + 1}</span><button type="button" class="icon-btn danger-hover" data-action="remove-check-rule" data-index="${ruleIndex}" title="Remove rule" aria-label="Remove rule">${icon('trash', 15)}</button></div>`;
      card += fieldHtml('Rule type', selectHtml(`checkRuleType-${ruleIndex}`, CHECK_TYPE_ITEMS, type));
      if (type === 'row_count') {
        card += `<div class="check-inline-grid">${fieldHtml('Comparison', selectHtml(`checkRuleOp-${ruleIndex}`, CHECK_OP_ITEMS, rule.op || 'gte'))}${fieldHtml('Rows', `<input id="checkRuleValue-${ruleIndex}" class="text-input" type="number" min="0" step="1" value="${esc(rule.value ?? 1)}" autocomplete="off">`)}</div>`;
      } else if (type === 'no_empty') {
        card += fieldHtml('Column', columnSelectHtml(`checkRuleColumn-${ruleIndex}`, columns, rule.column || '', { placeholder: 'Choose a column…' }));
      } else if (type === 'unique') {
        const cols = Array.isArray(rule.columns) ? rule.columns : [];
        card += '<div class="field-label" style="margin-bottom:6px">Columns that must be unique together</div>';
        if (!columns.length) card += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
        else card += `<div class="check-list">${columns.map((column) => `<div class="check-row ${cols.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk check-unique-col" data-rule="${ruleIndex}" data-col="${esc(column)}" ${cols.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
        card += '<p class="field-hint">Tick one or more columns. A row fails when its combination of values already appeared.</p>';
      } else if (type === 'allowed') {
        card += fieldHtml('Column', columnSelectHtml(`checkRuleColumn-${ruleIndex}`, columns, rule.column || '', { placeholder: 'Choose a column…' }));
        const valuesText = Array.isArray(rule.values) ? rule.values.join(', ') : (rule.values || '');
        card += fieldHtml('Allowed values', `<input id="checkRuleValues-${ruleIndex}" class="text-input" value="${esc(valuesText)}" placeholder="West, East, South, North" autocomplete="off" spellcheck="false">`, 'Separate values with commas. Empty cells are ignored here; add a No empty values rule to reject them.');
      } else if (type === 'regex') {
        card += fieldHtml('Column', columnSelectHtml(`checkRuleColumn-${ruleIndex}`, columns, rule.column || '', { placeholder: 'Choose a column…' }));
        card += fieldHtml('Pattern (regular expression)', `<input id="checkRulePattern-${ruleIndex}" class="text-input" value="${esc(rule.pattern || '')}" placeholder="^[A-Z]{2}-[0-9]+$" autocomplete="off" spellcheck="false">`, 'Uses Python regular expressions. An invalid pattern stops the check with a clear error.');
        card += `<div class="field-row">${fieldHtml('Match', selectHtml(`checkRuleRegexMode-${ruleIndex}`, [{ value: 'match', label: 'Entire value matches' }, { value: 'find', label: 'Value contains a match' }], rule.mode || 'match'))}<div class="form-block"><label class="check-line"><input type="checkbox" id="checkRuleRegexAllowEmpty-${ruleIndex}" class="chk" ${rule.allow_empty ? 'checked' : ''}><span>Allow empty values</span></label></div></div>`;
      } else if (type === 'reference') {
        const earlier = state.project.steps.slice(0, index);
        const stepItems = [{ value: '', label: 'Choose an earlier step…' }].concat(earlier.map((item, i) => ({ value: item.id, label: `${i + 1}. ${item.name || metaFor(item.type).label}` })));
        if (rule.other_step && !earlier.some((item) => item.id === rule.other_step)) stepItems.push({ value: rule.other_step, label: `${rule.other_step} (not available)` });
        const otherColumns = rule.other_step ? columnsForStep(rule.other_step) : [];
        card += fieldHtml('Column in this step', columnSelectHtml(`checkRuleColumn-${ruleIndex}`, columns, rule.column || '', { placeholder: 'Choose a column…' }));
        card += fieldHtml('Earlier step to check against', selectHtml(`checkRuleOtherStep-${ruleIndex}`, stepItems, rule.other_step || ''));
        card += fieldHtml('Column in that step', columnSelectHtml(`checkRuleOtherColumn-${ruleIndex}`, otherColumns, rule.other_column || '', { placeholder: otherColumns.length ? 'Choose a column…' : 'Enter a column name…' }));
        card += `<div class="form-block"><label class="check-line"><input type="checkbox" id="checkRuleRefAllowEmpty-${ruleIndex}" class="chk" ${rule.allow_empty !== false ? 'checked' : ''}><span>Allow empty values</span></label></div>`;
      }
      html += `<div class="check-rule-card">${card}</div>`;
    });
    html += `<button type="button" class="btn btn-secondary btn-block" data-action="add-check-rule">${icon('plus', 15)} Add a check rule</button>`;
    return html;
  },
  bind(step, index) {
    const config = step.config;
    const columns = inputColumnsAt(index);
    if (!Array.isArray(config.checks)) config.checks = [];
    config.checks.forEach((rule, ruleIndex) => {
      on(`checkRuleType-${ruleIndex}`, 'change', (event) => {
        const type = event.target.value;
        const next = { type };
        if (type === 'row_count') { next.op = 'gte'; next.value = 1; }
        else if (type === 'no_empty') next.column = columns[0] || '';
        else if (type === 'unique') next.columns = columns.length ? [columns[0]] : [];
        else if (type === 'regex') { next.column = columns[0] || ''; next.pattern = ''; next.mode = 'match'; next.allow_empty = false; }
        else if (type === 'reference') {
          const earlier = state.project.steps.slice(0, index);
          next.column = columns[0] || '';
          next.other_step = earlier.length ? earlier[earlier.length - 1].id : '';
          next.other_column = '';
          next.allow_empty = true;
        }
        else { next.column = columns[0] || ''; next.values = []; }
        config.checks[ruleIndex] = next;
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
      on(`checkRuleOp-${ruleIndex}`, 'change', (event) => { rule.op = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
      on(`checkRuleValue-${ruleIndex}`, 'input', (event) => { rule.value = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
      on(`checkRuleColumn-${ruleIndex}`, 'change', (event) => { rule.column = event.target.value; markDirty(); renderFlow(false); schedulePreview(90); });
      on(`checkRuleValues-${ruleIndex}`, 'input', (event) => {
        rule.values = event.target.value.split(',').map((part) => part.trim()).filter((part) => part !== '');
        markDirty();
        renderFlow(false);
        schedulePreview(420);
      });
      on(`checkRulePattern-${ruleIndex}`, 'input', (event) => { rule.pattern = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
      on(`checkRuleRegexMode-${ruleIndex}`, 'change', (event) => { rule.mode = event.target.value; markDirty(); renderFlow(false); schedulePreview(80); });
      on(`checkRuleRegexAllowEmpty-${ruleIndex}`, 'change', (event) => { rule.allow_empty = event.target.checked; markDirty(); schedulePreview(80); });
      on(`checkRuleOtherStep-${ruleIndex}`, 'change', (event) => { rule.other_step = event.target.value; rule.other_column = ''; markDirty(); renderInspector(); renderFlow(false); schedulePreview(90); });
      on(`checkRuleOtherColumn-${ruleIndex}`, 'change', (event) => { rule.other_column = event.target.value; markDirty(); renderFlow(false); schedulePreview(90); });
      on(`checkRuleRefAllowEmpty-${ruleIndex}`, 'change', (event) => { rule.allow_empty = event.target.checked; markDirty(); schedulePreview(80); });
      $$(`.check-unique-col[data-rule="${ruleIndex}"]`).forEach((checkbox) => {
        checkbox.addEventListener('change', () => {
          const checked = new Set($$(`.check-unique-col[data-rule="${ruleIndex}"]`).filter((el) => el.checked).map((el) => el.dataset.col));
          rule.columns = columns.filter((column) => checked.has(column));
          markDirty();
          renderInspector();
          renderFlow(false);
          schedulePreview(70);
        });
      });
    });
  }
};

/* --- Export file --- */
STEP_RENDERERS.export = {
  render(step, index) {
    const config = step.config;
    const format = config.format || 'csv';
    const showDelimiter = ['auto', 'csv'].includes(format);
    let html = fieldHtml('Destination file', `<div class="input-group"><input id="exportPath" class="text-input" value="${esc(config.path || '')}" placeholder="exports/summary.csv" autocomplete="off" spellcheck="false"><button type="button" class="btn btn-secondary btn-compact" id="exportBrowse">${icon('folder', 15)} Browse</button></div>`, 'A relative path uses the project folder. New folders are created automatically. Use <code>s3://bucket/key.csv</code> or <code>sftp://user@host/path.csv</code> to upload on Run (install <code>boto3</code> or <code>paramiko</code>). Split into folders by column is for local folders only.');
    html += fieldHtml('File format', selectHtml('exportFormat', [
      { value: 'csv', label: 'CSV (comma-separated)' }, { value: 'tsv', label: 'TSV (tab-separated)' }, { value: 'json', label: 'JSON records' }, { value: 'parquet', label: 'Parquet file (.parquet)' }, { value: 'xlsx', label: 'Excel workbook (.xlsx)' }, { value: 'auto', label: 'Detect from file extension' }
    ], format));
    if (showDelimiter) {
      html += fieldHtml('Delimiter', selectHtml('exportDelimiter', [
        { value: ',', label: 'Comma ( , )' }, { value: ';', label: 'Semicolon ( ; )' }, { value: '\t', label: 'Tab' }, { value: '|', label: 'Pipe ( | )' }
      ], config.delimiter ?? ','), format === 'auto' ? 'Used when the file extension is .csv or .txt.' : '');
    }
    const isParquet = format === 'parquet' || (format === 'auto' && /\.parquet$/i.test(String(config.path || '')));
    if (isParquet) {
      const columns = inputColumnsAt(index);
      html += fieldHtml('Split into folders by column', columnSelectHtml('exportPartition', columns, config.partition_by || '', { placeholder: 'Do not split (write one file)' }), 'Optional. For Parquet exports, write one folder for each value of this column, such as <code>region=West/part-0001.parquet</code>. The destination is a folder. The split column is stored in the folder name; loading the folder adds it back.');
      if (config.partition_by) html += callout('This export writes a folder instead of one file. Press Run to create or replace the folder at this path.', 'warn', 'alert');
    }
    html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="exportAuto" class="chk" ${config.auto_export !== false ? 'checked' : ''}><span>Write this file when I press <strong>Run</strong></span></label></div>`;
    const isFolderExport = isParquet && !!config.partition_by;
    if (config.auto_export !== false) {
      html += isFolderExport
        ? callout('Press <strong>Run</strong> to write the folder. Running again replaces the current folder at this path.', 'warn', 'alert')
        : callout('Press <strong>Run</strong> to write the file. Running again replaces the current file at this path.', 'warn', 'alert');
    }
    else html += callout('Automatic export is off. This step only previews the rows; no file is written.', 'info');
    return html;
  },
  bind(step) {
    const config = step.config;
    on('exportPath', 'change', (event) => { config.path = event.target.value.trim(); markDirty(); renderFlow(false); schedulePreview(60); });
    on('exportBrowse', 'click', () => browseForExport(step));
    on('exportFormat', 'change', (event) => {
      const format = event.target.value;
      config.format = format;
      if (!['parquet', 'auto'].includes(format)) config.partition_by = '';
      if (format !== 'auto' && config.path) {
        const newExt = { csv: '.csv', tsv: '.tsv', json: '.json', parquet: '.parquet', xlsx: '.xlsx' }[format];
        const match = String(config.path).match(/\.[^./\\]+$/);
        if (match && ['.csv', '.tsv', '.json', '.parquet', '.xlsx'].includes(match[0].toLowerCase())) config.path = config.path.slice(0, -match[0].length) + newExt;
      }
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('exportDelimiter', 'change', (event) => { config.delimiter = event.target.value; markDirty(); schedulePreview(70); });
    on('exportPartition', 'change', (event) => { config.partition_by = event.target.value; markDirty(); renderInspector(); renderFlow(false); schedulePreview(70); });
    on('exportAuto', 'change', (event) => { config.auto_export = event.target.checked; markDirty(); renderInspector(); renderFlow(false); schedulePreview(70); });
  }
};

/* --- Export to database --- */
STEP_RENDERERS.db_export = {
  render(step, index) {
    const config = step.config;
    if (!config.mode) config.mode = 'replace';
    const columns = inputColumnsAt(index);
    const connections = Array.isArray(state.project.connections) ? state.project.connections : [];
    const conn = dbConnectionById(config.connection);
    let html = '';
    if (!connections.length) {
      html += callout('No database connections are saved in this project yet. Add a SQLite, DuckDB, or PostgreSQL connection before you export to a table.', 'warn', 'alert');
      html += `<button type="button" class="btn btn-primary btn-block" data-action="db-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} New connection</button>`;
      html += `<div class="form-tip" style="margin-top:10px">${icon('info', 15)}<span>Connections are saved with the project. SQLite and DuckDB use a file on this computer. PostgreSQL uses a server you can reach.</span></div>`;
      return html;
    }
    const items = [{ value: '', label: 'Choose a saved connection…' }].concat(connections.map((item) => ({ value: item.id, label: `${item.name} · ${databaseKindName(item.kind)}` })));
    if (config.connection && !conn) items.push({ value: config.connection, label: `${config.connection} (not available)` });
    html += fieldHtml('Connection', `<div class="input-group"><div class="input-grow">${selectHtml('dbConnection', items, config.connection || '')}</div><button type="button" class="btn btn-secondary btn-compact" data-action="manage-connections" title="Manage saved connections">${icon('database', 15)} Manage</button></div>`, 'Connections are saved with the project.');
    if (config.connection && !conn) html += callout('This connection is not saved in this project anymore. Choose another connection, or open Manage to add one.', 'warn', 'alert');
    if (!conn) {
      html += `<button type="button" class="btn btn-secondary btn-block" data-action="db-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} Add a connection</button>`;
      return html;
    }
    html += fieldHtml('How to write', selectHtml('dbExportMode', [
      { value: 'replace', label: 'Replace table (drop it, then create it again)' },
      { value: 'append', label: 'Append rows to an existing table' },
      { value: 'upsert', label: 'Update or insert rows (match key columns)' }
    ], config.mode), config.mode === 'upsert'
      ? 'Updates rows whose key columns match an existing row, and inserts rows with new keys. The table is created if it does not exist.'
      : (config.mode === 'append'
        ? 'Adds rows to a table that already exists. The columns in this step must match columns in that table.'
        : 'Drops the table if it exists, creates it again with columns from this step, and writes every row.'));
    if (conn.kind === 'postgres' || conn.kind === 'duckdb' || conn.kind === 'sqlserver') {
      const schemaHint = conn.kind === 'duckdb' ? 'Optional. Leave blank to use the default schema, usually main. For an existing table, enter its schema.' : conn.kind === 'sqlserver' ? 'Optional. Leave blank to use the default schema, usually dbo. For an existing table, enter its schema.' : 'Optional. Leave blank to use the default schema, usually public. For an existing table, enter its schema.';
      html += fieldHtml('Schema', `<input id="dbExportSchema" class="text-input" value="${esc(config.schema || '')}" placeholder="${conn.kind === 'duckdb' ? 'main' : conn.kind === 'sqlserver' ? 'dbo' : 'public'}" autocomplete="off" spellcheck="false">`, schemaHint);
    }
    const nameHint = config.mode === 'append'
      ? 'Type an existing table name. Its columns must match the columns in this step.'
      : (config.mode === 'upsert'
        ? 'Type the target table name. If it does not exist, Run creates it from this step.'
        : 'Type a name for the new table, or an existing table to replace.');
    html += fieldHtml('Table name', `<input id="dbExportTable" class="text-input" value="${esc(config.table || '')}" placeholder="${config.mode === 'append' ? 'existing_table' : 'new_table'}" autocomplete="off" spellcheck="false">`, nameHint);
    if (config.mode === 'upsert') {
      if (!Array.isArray(config.key_columns)) config.key_columns = [];
      if (!Array.isArray(config.update_columns)) config.update_columns = [];
      const keys = config.key_columns;
      const updates = config.update_columns.filter((column) => !keys.includes(column));
      config.update_columns = updates;
      html += `<div class="form-section-row"><span class="form-section-title">Key columns (required)</span><span class="count-badge">${keys.length ? `${keys.length} selected` : 'None'}</span></div>`;
      if (!columns.length) html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
      else html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${keys.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk upsert-key-check" data-col="${esc(column)}" ${keys.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      html += '<p class="field-hint">A row matches when every key column equals an existing row. New keys insert a row; matching keys update the columns below.</p>';
      const updateChoices = columns.filter((column) => !keys.includes(column));
      html += `<div class="form-section-row"><span class="form-section-title">Columns to update</span><span class="count-badge">${updates.length ? `${updates.length} selected` : 'All other columns'}</span></div>`;
      if (updateChoices.length) html += `<div class="check-list">${updateChoices.map((column) => `<div class="check-row ${updates.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk upsert-update-check" data-col="${esc(column)}" ${updates.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      html += '<p class="field-hint">Leave all unchecked to update every non-key column when a key matches. Key columns keep the matched row value.</p>';
      html += callout('Preview does not change the database. Press <strong>Run</strong> to update existing rows and insert new rows. If the table is missing, Run creates it from this step and inserts every row.', 'warn', 'alert');
    } else if (config.mode === 'append') {
      const skip = !!config.skip_existing;
      const keys = Array.isArray(config.key_columns) ? config.key_columns : [];
      html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="dbExportSkip" class="chk" ${skip ? 'checked' : ''}><span>Skip rows whose keys already exist</span></label><p class="field-hint">A row is skipped when every key column already matches a row in the table. A key that repeats in this step is also skipped after the first row.</p></div>`;
      if (skip) {
        html += `<div class="form-section-row"><span class="form-section-title">Key columns</span><span class="count-badge">${keys.length ? `${keys.length} selected` : 'None'}</span></div>`;
        if (!columns.length) html += callout('There are no input columns yet. Fix the previous step first.', 'warn', 'alert');
        else html += `<div class="check-list">${columns.map((column) => `<div class="check-row ${keys.includes(column) ? 'is-checked' : ''}"><label class="check-main"><input type="checkbox" class="chk append-key-check" data-col="${esc(column)}" ${keys.includes(column) ? 'checked' : ''}><span class="col-name">${esc(column)}</span></label></div>`).join('')}</div>`;
      }
      html += skip
        ? callout('Preview does not change the database. Press <strong>Run</strong> to add new rows to the table. Rows whose keys already exist are skipped.', 'warn', 'alert')
        : callout('Preview does not change the database. Press <strong>Run</strong> to add rows to the table. Running again adds the rows again.', 'warn', 'alert');
      html += `<div class="form-tip">${icon('info', 15)}<span>Append rows needs a table that already exists. To create a table from this step, choose Replace table first.</span></div>`;
    } else {
      html += callout('Preview does not change the database. Press <strong>Run</strong> to write the table. Run drops this table if it exists, creates it again, and writes every row.', 'warn', 'alert');
      html += `<div class="form-tip">${icon('info', 15)}<span>Replace table chooses column types from the data: whole numbers → integer, decimals → decimal, true/false → boolean, and other values → text.</span></div>`;
    }
    return html;
  },
  bind(step) {
    const config = step.config;
    on('dbConnection', 'change', (event) => {
      config.connection = event.target.value;
      config.schema = '';
      config.table = '';
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('dbExportMode', 'change', (event) => {
      config.mode = event.target.value;
      if (config.mode !== 'append') config.skip_existing = false;
      if (config.mode === 'upsert') {
        if (!Array.isArray(config.key_columns)) config.key_columns = [];
        if (!Array.isArray(config.update_columns)) config.update_columns = [];
      }
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('dbExportSchema', 'input', (event) => {
      config.schema = event.target.value;
      markDirty();
      renderFlow(false);
      schedulePreview(320);
    });
    on('dbExportTable', 'input', (event) => {
      config.table = event.target.value;
      markDirty();
      renderFlow(false);
      schedulePreview(320);
    });
    on('dbExportSkip', 'change', (event) => {
      config.skip_existing = event.target.checked;
      if (!Array.isArray(config.key_columns)) config.key_columns = [];
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    $$('.append-key-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const checked = new Set($$('.append-key-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.key_columns = inputColumnsAt(stepIndex(step)).filter((column) => checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
    $$('.upsert-key-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const columns = inputColumnsAt(stepIndex(step));
        const checked = new Set($$('.upsert-key-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.key_columns = columns.filter((column) => checked.has(column));
        config.update_columns = (Array.isArray(config.update_columns) ? config.update_columns : []).filter((column) => !checked.has(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
    $$('.upsert-update-check').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const columns = inputColumnsAt(stepIndex(step));
        const keys = Array.isArray(config.key_columns) ? config.key_columns : [];
        const checked = new Set($$('.upsert-update-check').filter((el) => el.checked).map((el) => el.dataset.col));
        config.update_columns = columns.filter((column) => checked.has(column) && !keys.includes(column));
        markDirty();
        renderInspector();
        renderFlow(false);
        schedulePreview(70);
      });
    });
  }
};

/* --- Send to API --- */
function syncApiExportParamsFromForm(step) {
  if (!step || step.type !== 'api_export') return;
  const config = step.config || {};
  if (!Array.isArray(config.params)) config.params = [];
  $$('[data-apiexport-param-name]').forEach((input) => {
    const index = Number(input.dataset.apiexportParamName);
    if (config.params[index]) config.params[index].name = input.value;
  });
  $$('[data-apiexport-param-value]').forEach((input) => {
    const index = Number(input.dataset.apiexportParamValue);
    if (config.params[index]) config.params[index].value = input.value;
  });
}

STEP_RENDERERS.api_export = {
  render(step, index) {
    const config = step.config;
    const connections = Array.isArray(state.project.api_connections) ? state.project.api_connections : [];
    const googleWritable = (item) => API_GOOGLE_PROVIDERS.includes(apiProvider(item));
    const canSend = (item) => apiProvider(item) === 'rest' || (googleWritable(item) && item.allow_writes === true);
    const sendable = connections.filter(canSend);
    if (!Array.isArray(config.params)) config.params = [];
    if (!config.method) config.method = 'POST';
    const conn = apiConnectionById(config.connection);
    const columns = inputColumnsAt(index);
    let html = '';
    const columnsTip = `<div class="form-tip">${icon('info', 15)}<span>${columns.length ? `Each row is sent with these columns: ${esc(columns.join(', '))}.` : 'No input columns yet. Rows are sent with their column names as keys.'} Sign-in details, TLS check, and the connection timeout come from the saved API connection.</span></div>`;
    if (!sendable.length) {
      const hasGoogle = connections.some(googleWritable);
      html += callout(hasGoogle
        ? 'Send to API needs a REST API connection or a Google connection with Allow writes on. Open Manage to edit a Google connection, or add a REST connection.'
        : 'Send to API needs a REST API connection. Add one with a base URL and sign-in details.', 'warn', 'alert');
      html += `<button type="button" class="btn btn-primary btn-block" data-action="api-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} New API connection</button>`;
      html += `<div class="form-tip" style="margin-top:10px">${icon('info', 15)}<span>Google Sheets, BigQuery, and Airtable connections read data in Load from API steps. Send to API uses REST connections and Google connections with Allow writes on.</span></div>`;
      return html;
    }
    const providerLabel = (item) => {
      const provider = apiProvider(item);
      if (provider === 'rest') return item.base_url || 'no base URL';
      return `${API_PROVIDER_LABEL[provider]}${item.allow_writes ? ' · writes on' : ' · read-only'}`;
    };
    const items = [{ value: '', label: 'Choose a saved API connection…' }].concat(sendable.map((item) => ({ value: item.id, label: `${item.name} · ${providerLabel(item)}` })));
    if (config.connection && !conn) items.push({ value: config.connection, label: `${config.connection} (not available)` });
    else if (config.connection && conn && !sendable.some((item) => item.id === conn.id)) items.push({ value: config.connection, label: `${conn.name} (cannot send)` });
    html += fieldHtml('Connection', `<div class="input-group"><div class="input-grow">${selectHtml('apiExportConnection', items, config.connection || '')}</div><button type="button" class="btn btn-secondary btn-compact" data-action="manage-apis" title="Manage saved API connections">${icon('api', 15)} Manage</button></div>`, 'Send to API uses REST connections and Google connections with Allow writes on.');
    if (config.connection && !conn) html += callout('This API connection is not saved in this project anymore. Choose another connection, or open Manage to add one.', 'warn', 'alert');
    if (conn && apiProvider(conn) === 'airtable') {
      html += callout('Airtable connections are read-only in PyMorph Studio. Choose a REST connection or a Google connection with Allow writes on.', 'warn', 'alert');
      return html;
    }
    if (conn && googleWritable(conn) && conn.allow_writes !== true) {
      html += callout(`This ${API_PROVIDER_LABEL[apiProvider(conn)]} connection has Allow writes off. Open Manage, edit the connection, and turn on Allow writes.`, 'warn', 'alert');
      return html;
    }
    if (!conn) {
      html += `<button type="button" class="btn btn-secondary btn-block" data-action="api-new-connection" data-step-id="${esc(step.id)}">${icon('plus', 15)} Add an API connection</button>`;
      return html;
    }
    const provider = apiProvider(conn);
    if (provider === 'google_sheets') {
      html += callout('<strong>Preview does not send the table.</strong> Press Run to send the rows shown above to Google Sheets. Append adds rows after the last row in the range. Update range writes the column header row first, then the rows, into the range.', 'warn', 'alert');
      html += fieldHtml('Spreadsheet ID or URL', `<input id="apiExportSpreadsheetId" class="text-input" value="${esc(config.spreadsheet_id || '')}" placeholder="1AbC... or https://docs.google.com/spreadsheets/d/.../edit" autocomplete="off" spellcheck="false">`, 'Paste the full Google Sheets URL or the spreadsheet ID.');
      html += fieldHtml('Range', `<input id="apiExportSheetRange" class="text-input" value="${esc(config.range || '')}" placeholder="Sheet2!A:D" autocomplete="off" spellcheck="false">`, 'The target range. For append, use the table range such as <code>Sheet2!A:D</code>. For update, include the header row such as <code>Sheet2!A1:D</code>.');
      html += fieldHtml('Write mode', selectHtml('apiExportWriteMode', [{ value: 'append', label: 'Append rows' }, { value: 'update', label: 'Update range' }], config.write_mode || 'append'));
      html += fieldHtml('Values', selectHtml('apiExportValueInput', [{ value: 'raw', label: 'Raw values' }, { value: 'user_entered', label: 'User-entered values (formulas and formats)' }], config.value_input || 'raw'));
      html += `<div class="form-block"><label class="check-line"><input type="checkbox" id="apiExportIncludeHeader" class="chk" ${config.include_header ? 'checked' : ''}><span>Include column header row when appending</span></label><p class="field-hint">Off by default. Turn it on when the target sheet has no header row yet. Update range always writes the header row first.</p></div>`;
      html += '<div class="form-section-row"><span class="form-section-title">Request controls</span></div>';
      html += `<div class="field-row">${fieldHtml('Timeout (seconds)', `<input id="apiExportTimeout" class="text-input" type="number" min="1" max="120" step="1" value="${esc(config.timeout ?? '')}" placeholder="Connection default" autocomplete="off">`)}${fieldHtml('Retries', `<input id="apiExportRetries" class="text-input" type="number" min="0" max="5" step="1" value="${esc(config.retries ?? 0)}" autocomplete="off">`)}</div>`;
      html += fieldHtml('Retry backoff (seconds)', `<input id="apiExportRetryBackoff" class="text-input" type="number" min="0" max="10" step="0.1" value="${esc(config.retry_backoff ?? 0.5)}" autocomplete="off">`, 'Retries apply to HTTP 429, 500, 502, 503, and 504 and to connection timeouts. The wait doubles after each try.');
      html += columnsTip;
      return html;
    }
    if (provider === 'bigquery') {
      html += callout('<strong>Preview does not send the table.</strong> Press Run to insert the rows shown above into BigQuery with insertAll. Each row gets a stable insertId, so a retry does not add the same row twice. BigQuery keeps these IDs for a short dedupe window only, so a repeated run in that window can have identical rows dropped.', 'warn', 'alert');
      html += fieldHtml('Project ID (optional)', `<input id="apiExportBigProject" class="text-input" value="${esc(config.project || '')}" placeholder="my-project" autocomplete="off" spellcheck="false">`, 'Used when the table path has two parts. Leave blank to use the <code>project_id</code> from the service account key.');
      html += fieldHtml('Dataset and table', `<input id="apiExportBigTable" class="text-input" value="${esc(config.table || '')}" placeholder="sales.orders" autocomplete="off" spellcheck="false">`, 'Use <code>dataset.table</code> or <code>project.dataset.table</code>. The table must already exist and the service account needs insert access.');
      html += '<div class="form-section-row"><span class="form-section-title">Request controls</span></div>';
      html += `<div class="field-row">${fieldHtml('Timeout (seconds)', `<input id="apiExportTimeout" class="text-input" type="number" min="1" max="120" step="1" value="${esc(config.timeout ?? '')}" placeholder="Connection default" autocomplete="off">`)}${fieldHtml('Retries', `<input id="apiExportRetries" class="text-input" type="number" min="0" max="5" step="1" value="${esc(config.retries ?? 0)}" autocomplete="off">`)}</div>`;
      html += fieldHtml('Retry backoff (seconds)', `<input id="apiExportRetryBackoff" class="text-input" type="number" min="0" max="10" step="0.1" value="${esc(config.retry_backoff ?? 0.5)}" autocomplete="off">`, 'Retries apply to HTTP 429, 500, 502, 503, and 504 and to connection timeouts. The wait doubles after each try.');
      html += columnsTip;
      return html;
    }
    const method = String(config.method || 'POST').toUpperCase();
    html += fieldHtml('Method', selectHtml('apiExportMethod', [{ value: 'POST', label: 'POST — send new data' }, { value: 'PUT', label: 'PUT — replace data' }, { value: 'PATCH', label: 'PATCH — update data' }], method));
    html += callout('<strong>Preview does not send the table.</strong> Press Run to send the rows shown above as JSON.', 'warn', 'alert');
    const baseHint = conn.base_url ? `Added to the base URL <code>${esc(conn.base_url)}</code>.` : 'Added to the connection base URL.';
    html += fieldHtml('Path or full URL', `<input id="apiExportPath" class="text-input" value="${esc(config.path || '')}" placeholder="/orders/import" autocomplete="off" spellcheck="false">`, `${baseHint} Use a full <code>http://</code> or <code>https://</code> URL to call another host. Leave blank to call the base URL.`);
    html += `<div class="form-block api-kv"><div class="form-section-row"><span class="form-section-title">Query parameters</span><span class="count-badge">${config.params.length}</span></div>`;
    config.params.forEach((param, i) => {
      html += `<div class="api-kv-row"><input class="text-input" data-apiexport-param-name="${i}" value="${esc(param.name || '')}" placeholder="name" aria-label="Query parameter name" autocomplete="off" spellcheck="false"><input class="text-input" data-apiexport-param-value="${i}" value="${esc(param.value ?? '')}" placeholder="value" aria-label="Query parameter value" autocomplete="off" spellcheck="false"><button type="button" class="icon-btn tiny subtle danger-hover" data-action="api-export-remove-param" data-index="${i}" title="Remove parameter">${icon('x', 14)}</button></div>`;
    });
    const envKey = '${API_KEY}';
    html += `<button type="button" class="btn btn-dashed" data-action="api-export-add-param">${icon('plus', 15)} Add parameter</button><p class="field-hint">Values can use environment variables, such as <code>${esc(envKey)}</code>. Set them in your environment or in a <code>.env</code> file in the project folder.</p></div>`;
    html += fieldHtml('Wrap rows in a JSON field', `<input id="apiExportBodyKey" class="text-input" value="${esc(config.body_key || '')}" placeholder="rows" autocomplete="off" spellcheck="false">`, 'Optional. Leave blank to send a JSON list of objects. For example, <code>rows</code> sends <code>{"rows": [...]}</code>.');
    html += '<div class="form-section-row"><span class="form-section-title">Request controls</span></div>';
    html += `<div class="field-row">${fieldHtml('Timeout (seconds)', `<input id="apiExportTimeout" class="text-input" type="number" min="1" max="120" step="1" value="${esc(config.timeout ?? '')}" placeholder="Connection default" autocomplete="off">`)}${fieldHtml('Retries', `<input id="apiExportRetries" class="text-input" type="number" min="0" max="5" step="1" value="${esc(config.retries ?? 0)}" autocomplete="off">`)}</div>`;
    html += fieldHtml('Retry backoff (seconds)', `<input id="apiExportRetryBackoff" class="text-input" type="number" min="0" max="10" step="0.1" value="${esc(config.retry_backoff ?? 0.5)}" autocomplete="off">`, 'Retries apply to HTTP 429, 500, 502, 503, and 504 and to connection timeouts. The wait doubles after each try.');
    html += `<div class="form-tip">${icon('info', 15)}<span>${columns.length ? `Each row is sent as an object with these columns: ${esc(columns.join(', '))}.` : 'No input columns yet. Rows are sent with their column names as keys.'} Sign-in details, headers, TLS check, and the connection timeout come from the saved API connection.</span></div>`;
    return html;
  },
  bind(step) {
    const config = step.config;
    on('apiExportConnection', 'change', (event) => {
      config.connection = event.target.value;
      markDirty();
      renderInspector();
      renderFlow(false);
      schedulePreview(70);
    });
    on('apiExportMethod', 'change', (event) => {
      config.method = event.target.value;
      markDirty();
      renderFlow(false);
      schedulePreview(70);
    });
    on('apiExportPath', 'input', (event) => {
      config.path = event.target.value;
      markDirty();
      renderFlow(false);
      schedulePreview(420);
    });
    $$('[data-apiexport-param-name], [data-apiexport-param-value]').forEach((input) => {
      input.addEventListener('input', () => {
        syncApiExportParamsFromForm(step);
        markDirty();
        renderFlow(false);
        schedulePreview(420);
      });
    });
    on('apiExportBodyKey', 'input', (event) => {
      config.body_key = event.target.value;
      markDirty();
      schedulePreview(420);
    });
    const bindInt = (id, key) => on(id, 'input', (event) => { const raw = event.target.value.trim(); const n = Number(raw); config[key] = raw === '' ? '' : (Number.isFinite(n) ? Math.round(n) : raw); markDirty(); schedulePreview(380); });
    bindInt('apiExportTimeout', 'timeout');
    bindInt('apiExportRetries', 'retries');
    on('apiExportRetryBackoff', 'input', (event) => {
      const raw = event.target.value.trim();
      const value = Number(raw);
      config.retry_backoff = raw === '' ? 0.5 : (Number.isFinite(value) ? value : raw);
      markDirty();
      schedulePreview(380);
    });
    const bindExportText = (id, key) => on(id, 'input', (event) => { config[key] = event.target.value; markDirty(); renderFlow(false); schedulePreview(420); });
    bindExportText('apiExportSpreadsheetId', 'spreadsheet_id');
    bindExportText('apiExportSheetRange', 'range');
    bindExportText('apiExportBigProject', 'project');
    bindExportText('apiExportBigTable', 'table');
    on('apiExportWriteMode', 'change', (event) => { config.write_mode = event.target.value; markDirty(); renderFlow(false); schedulePreview(70); });
    on('apiExportValueInput', 'change', (event) => { config.value_input = event.target.value; markDirty(); schedulePreview(70); });
    on('apiExportIncludeHeader', 'change', (event) => { config.include_header = event.target.checked; markDirty(); schedulePreview(70); });
  }
};

/* ---------------------------------------------------------------- Preview tools, diff, help, backups, templates, groups */

function comparePreviewValues(a, b, dir) {
  const emptyA = a === null || a === undefined || a === '';
  const emptyB = b === null || b === undefined || b === '';
  if (emptyA && emptyB) return 0;
  if (emptyA) return 1;
  if (emptyB) return -1;
  let result;
  if (typeof a === 'number' && typeof b === 'number') result = a - b;
  else if (typeof a === 'boolean' && typeof b === 'boolean') result = Number(a) - Number(b);
  else {
    const numA = typeof a === 'number' || (typeof a === 'string' && a.trim() !== '' && !Number.isNaN(Number(a)));
    const numB = typeof b === 'number' || (typeof b === 'string' && b.trim() !== '' && !Number.isNaN(Number(b)));
    if (numA && numB) result = Number(a) - Number(b);
    else result = String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: 'base' });
  }
  return dir === 'desc' ? -result : result;
}

function getPreviewSelectionCells(selection) {
  const view = state.previewView;
  if (!view || !selection || !Array.isArray(view.rows)) return [];
  const numbers = view.rows.map((item) => item.number);
  let start = numbers.indexOf(selection.anchorRow);
  let end = numbers.indexOf(selection.row);
  if (start < 0 || end < 0) return [];
  if (start > end) { const tmp = start; start = end; end = tmp; }
  const c1 = Math.max(0, Math.min(selection.anchorCol, selection.col));
  const c2 = Math.max(selection.anchorCol, selection.col);
  const cells = [];
  for (let r = start; r <= end; r += 1) {
    const row = view.rows[r].row || [];
    const line = [];
    for (let c = c1; c <= c2 && c < row.length; c += 1) line.push(row[c]);
    cells.push(line);
  }
  return cells;
}

function updateCellSelectionUI() {
  const body = $('#previewBody');
  const copyBtn = $('#copyCellsBtn');
  const cells = getPreviewSelectionCells(state.cellSelection);
  if (copyBtn) copyBtn.disabled = state.running || cells.length === 0;
  if (!body) return;
  const view = state.previewView;
  if (!view || !state.cellSelection) {
    body.querySelectorAll('td.is-selected').forEach((td) => td.classList.remove('is-selected'));
    return;
  }
  const numbers = view.rows.map((item) => item.number);
  let start = numbers.indexOf(state.cellSelection.anchorRow);
  let end = numbers.indexOf(state.cellSelection.row);
  if (start < 0 || end < 0) return;
  if (start > end) { const tmp = start; start = end; end = tmp; }
  const c1 = Math.min(state.cellSelection.anchorCol, state.cellSelection.col);
  const c2 = Math.max(state.cellSelection.anchorCol, state.cellSelection.col);
  const rowsToMark = new Set(numbers.slice(start, end + 1));
  body.querySelectorAll('td[data-action="select-cell"]').forEach((td) => {
    const rn = Number(td.dataset.row);
    const ci = Number(td.dataset.col);
    td.classList.toggle('is-selected', rowsToMark.has(rn) && ci >= c1 && ci <= c2);
  });
}

function clearCellSelection() {
  if (!state.cellSelection) return;
  state.cellSelection = null;
  updateCellSelectionUI();
}

function fallbackCopyText(text) {
  try {
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.left = '-9999px';
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand('copy');
    area.remove();
    return ok;
  } catch (error) { return false; }
}

function copyTextWithFallback(text) {
  if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
    return navigator.clipboard.writeText(text).then(() => true).catch(() => fallbackCopyText(text));
  }
  return Promise.resolve(fallbackCopyText(text));
}

function copySelectionToClipboard() {
  if (!state.cellSelection) return false;
  const cells = getPreviewSelectionCells(state.cellSelection);
  if (!cells.length) return false;
  const count = cells.reduce((sum, row) => sum + row.length, 0);
  const text = cells.map((row) => row.map((value) => value === null || value === undefined ? '' : String(value)).join('\t')).join('\n');
  copyTextWithFallback(text).then((ok) => {
    if (ok) toast(`Copied ${plural(count, 'cell', 'cells')}.`, 'success', 2000);
    else toast('Could not copy cells. Check the clipboard permission.', 'error', 3600);
  });
  return true;
}

function csvQuote(value) {
  if (value === null || value === undefined) return '';
  const text = typeof value === 'object' ? JSON.stringify(value) : String(value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function exportPreviewCsv() {
  const view = state.previewView;
  const step = getSelectedStep();
  if (!view || !view.columns.length) { toast('No preview rows to export.', 'info', 2400); return; }
  const lines = [view.columns.map(csvQuote).join(',')];
  view.rows.forEach((item) => lines.push((item.row || []).map(csvQuote).join(',')));
  const blob = new Blob([`${lines.join('\r\n')}\r\n`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `preview-${slugify((step && step.name) || 'rows')}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function formatDiffValue(value) {
  if (value === null || value === undefined) return '';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

function diffRowsHtml(columns, rows) {
  const cols = Array.isArray(columns) ? columns : [];
  if (!rows || !rows.length) return '<div class="diff-empty">None</div>';
  const head = cols.map((c) => `<th>${esc(c)}</th>`).join('');
  const body = rows.map((row) => `<tr>${(Array.isArray(row) ? row : []).map((value) => `<td>${esc(formatDiffValue(value))}</td>`).join('')}</tr>`).join('');
  return `<div class="diff-table-wrap"><table class="diff-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function diffResultHtml(data) {
  if (!data) return '';
  const fromName = (data.from && data.from.name) || 'From step';
  const toName = (data.to && data.to.name) || 'To step';
  const head = `<div class="diff-section"><h4>${esc(fromName)} → ${esc(toName)}</h4></div>`;
  if (data.same) return `${head}<div class="diff-same">${icon('check', 15)} No changes between these steps.</div>`;
  const tiles = `
    <div class="diff-summary">
      <div class="diff-tile"><div class="diff-tile-num">${formatInt(data.row_count_before)} → ${formatInt(data.row_count_after)}</div><div class="diff-tile-label">Rows before → after</div></div>
      <div class="diff-tile added"><div class="diff-tile-num">+${formatInt(data.added_count)}</div><div class="diff-tile-label">Rows added</div></div>
      <div class="diff-tile removed"><div class="diff-tile-num">−${formatInt(data.removed_count)}</div><div class="diff-tile-label">Rows removed</div></div>
      <div class="diff-tile changed"><div class="diff-tile-num">${formatInt(data.changed_count)}</div><div class="diff-tile-label">Rows changed</div></div>
    </div>`;
  const addedCols = Array.isArray(data.columns_added) ? data.columns_added : [];
  const removedCols = Array.isArray(data.columns_removed) ? data.columns_removed : [];
  const colHtml = (addedCols.length || removedCols.length)
    ? `<div class="diff-section"><h4>Columns</h4>${addedCols.map((c) => `<span class="diff-chip added">+ ${esc(c)}</span>`).join('')}${removedCols.map((c) => `<span class="diff-chip removed">− ${esc(c)}</span>`).join('')}</div>`
    : '';
  const changed = Array.isArray(data.changed_rows) ? data.changed_rows : [];
  let changedHtml = '';
  if (data.changed_count > 0) {
    const rows = changed.map((item) => {
      const cells = Array.isArray(item.cells) ? item.cells : [];
      return cells.map((cell) => `<tr><td>${formatInt(item.row)}</td><td>${esc(cell.column)}</td><td>${esc(formatDiffValue(cell.before))}</td><td>${esc(formatDiffValue(cell.after))}</td></tr>`).join('');
    }).join('');
    changedHtml = `<div class="diff-section"><h4>Changed values</h4>${rows ? `<div class="diff-table-wrap"><table class="diff-table"><thead><tr><th>Row</th><th>Column</th><th>Before</th><th>After</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<div class="diff-empty">No cell details.</div>'}</div>`;
  }
  const addedRows = Array.isArray(data.added_rows) ? data.added_rows : [];
  const removedRows = Array.isArray(data.removed_rows) ? data.removed_rows : [];
  const addedHtml = data.added_count > 0 ? `<div class="diff-section"><h4>Rows added (sample)</h4>${diffRowsHtml(data.columns_after, addedRows)}</div>` : '';
  const removedHtml = data.removed_count > 0 ? `<div class="diff-section"><h4>Rows removed (sample)</h4>${diffRowsHtml(data.columns_before, removedRows)}</div>` : '';
  const note = data.truncated ? '<p class="diff-note">Showing the first samples; counts are complete.</p>' : '';
  return `${head}${tiles}${colHtml}${note}${changedHtml}${addedHtml}${removedHtml}`;
}

function openDiffModal() {
  if (!state.project) return;
  const step = getSelectedStep();
  const steps = state.project.steps || [];
  if (!step || steps.length < 2) { toast('Add at least two steps to compare.', 'info', 3000); return; }
  const index = stepIndex(step);
  const previous = index > 0 ? steps[index - 1] : steps.find((item) => item.id !== step.id);
  const items = steps.map((item, i) => ({ value: item.id, label: `${i + 1}. ${item.name || metaFor(item.type).label}` }));
  showModal(`<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Compare steps">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('columns', 18)}</span><div><h3>Compare steps</h3><p>See what changed between two steps in this workflow.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      <div class="field-row">${fieldHtml('From step', selectHtml('diffFromStep', items, previous ? previous.id : ''))}${fieldHtml('To step', selectHtml('diffToStep', items, step.id))}</div>
      <div class="form-block"><button type="button" class="btn btn-primary" id="runDiffBtn">${icon('refresh', 15)} Compare</button></div>
      <div id="diffResult"><div class="loading-pane"><span class="big-spinner"></span><span>Comparing steps…</span></div></div>
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Close</button></div>
  </div></div>`, { type: 'plain' });
  on('runDiffBtn', 'click', runDiff);
  on('diffFromStep', 'change', runDiff);
  on('diffToStep', 'change', runDiff);
  runDiff();
}

async function runDiff() {
  const fromEl = $('#diffFromStep');
  const toEl = $('#diffToStep');
  const resultEl = $('#diffResult');
  const button = $('#runDiffBtn');
  if (!fromEl || !toEl || !resultEl) return;
  const fromId = fromEl.value;
  const toId = toEl.value;
  if (fromId === toId) {
    resultEl.innerHTML = callout('Choose two different steps.', 'warn', 'alert');
    return;
  }
  if (button) button.disabled = true;
  resultEl.innerHTML = '<div class="loading-pane"><span class="big-spinner"></span><span>Comparing steps…</span></div>';
  try {
    const data = await postJson('/api/diff', {
      project: state.project, project_dir: state.projectDir || null, project_path: state.path || null,
      from_step_id: fromId, to_step_id: toId
    });
    const target = $('#diffResult');
    if (target) target.innerHTML = diffResultHtml(data);
  } catch (error) {
    const target = $('#diffResult');
    if (target) target.innerHTML = callout(esc(error.message || String(error)), 'warn', 'alert');
  } finally {
    const btn = $('#runDiffBtn');
    if (btn) btn.disabled = false;
  }
}

function renderHelpMarkdown(md) {
  const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
  const inline = (text) => {
    let out = esc(text);
    out = out.replace(/`([^`]+)`/g, '<code>$1</code>');
    out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    out = out.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (match, label, url) => {
      if (/^https?:\/\//i.test(url)) return `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`;
      return `<span class="help-doc-link">${label}</span>`;
    });
    return out;
  };
  let html = '';
  let inCode = false;
  let code = [];
  let listType = null;
  const flushList = () => { if (listType) { html += `</${listType}>`; listType = null; } };
  for (let li = 0; li < lines.length; li += 1) {
    const line = lines[li];
    if (/^```/.test(line.trim())) {
      if (inCode) { html += `<pre class="help-code"><code>${esc(code.join('\n'))}</code></pre>`; code = []; inCode = false; }
      else { flushList(); inCode = true; }
      continue;
    }
    if (inCode) { code.push(line); continue; }
    if (/^\s*$/.test(line)) { flushList(); continue; }
    let match = line.match(/^(#{1,4})\s+(.*)$/);
    if (match) {
      flushList();
      const level = match[1].length;
      html += `<h${level}>${inline(match[2].replace(/\s+#+\s*$/, ''))}</h${level}>`;
      continue;
    }
    if (/^(---|\*\*\*|___)\s*$/.test(line)) { flushList(); html += '<hr>'; continue; }
    if (/^\s*\|.*\|\s*$/.test(line)) {
      flushList();
      const rows = [];
      while (li < lines.length && /^\s*\|.*\|\s*$/.test(lines[li])) {
        const cells = lines[li].trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim());
        if (!cells.every((cell) => /^:?-{2,}:?$/.test(cell))) rows.push(cells);
        li += 1;
      }
      li -= 1;
      if (rows.length) {
        const head = rows[0].map((cell) => `<th>${inline(cell)}</th>`).join('');
        const body = rows.slice(1).map((cells) => `<tr>${cells.map((cell) => `<td>${inline(cell)}</td>`).join('')}</tr>`).join('');
        html += `<div class="help-table-wrap"><table class="help-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
      }
      continue;
    }
    match = line.match(/^\s*[-*]\s+(.*)$/);
    if (match) {
      if (listType !== 'ul') { flushList(); listType = 'ul'; html += '<ul>'; }
      html += `<li>${inline(match[1])}</li>`;
      continue;
    }
    match = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (match) {
      if (listType !== 'ol') { flushList(); listType = 'ol'; html += '<ol>'; }
      html += `<li>${inline(match[1])}</li>`;
      continue;
    }
    match = line.match(/^>\s?(.*)$/);
    if (match) { flushList(); html += `<blockquote>${inline(match[1])}</blockquote>`; continue; }
    flushList();
    html += `<p>${inline(line)}</p>`;
  }
  if (inCode) html += `<pre class="help-code"><code>${esc(code.join('\n'))}</code></pre>`;
  else flushList();
  return html;
}

function projectHelpHtml() {
  const project = ensureProjectMeta(state.project);
  if (!project) return '';
  const params = runParamDefinitions();
  const steps = project.steps || [];
  const paramsHtml = params.length
    ? `<div class="help-project-block"><h4>Parameters</h4>${params.map((item) => `<div class="help-param-line"><code>${esc(item.name)}</code>${item.default ? ` — default: ${esc(item.default)}` : ''}${item.description ? ` · ${esc(item.description)}` : ''}</div>`).join('')}</div>`
    : '';
  const stepsHtml = steps.length
    ? `<ol class="help-step-list">${steps.map((step, i) => `<li><strong>${esc(step.name || metaFor(step.type).label)}</strong> <code>${esc(metaFor(step.type).label)}</code><br><span>${esc(stepSummary(step, i))}</span></li>`).join('')}</ol>`
    : '<p>No steps yet.</p>';
  return `<div class="help-project-meta">
    <div class="help-project-block"><h4>${esc(project.name || 'Untitled project')} — project instructions</h4><p>${project.description ? esc(project.description) : 'No project instructions for this project.'}</p></div>
    ${paramsHtml}
    <div class="help-project-block"><h4>Steps</h4>${stepsHtml}</div>
  </div>`;
}

function helpContentHtml() {
  if (!helpUI) return '';
  const tab = helpUI.tab || 'project';
  if (tab === 'project') return projectHelpHtml();
  if (helpUI.error) return callout(esc(helpUI.error), 'warn', 'alert');
  if (!helpCache) return '<div class="loading-pane"><span class="big-spinner"></span><span>Loading help…</span></div>';
  const key = tab === 'tutorial' ? 'tutorial' : tab === 'projects' ? 'tutorial_projects' : 'changelog';
  return renderHelpMarkdown(helpCache[key] || '');
}

function helpModalHtml() {
  const tabs = [
    ['project', 'This project', 'helpTabProject'], ['tutorial', 'Tutorial', 'helpTabTutorial'],
    ['projects', 'Tutorial projects', 'helpTabProjects'], ['changes', "What's new", 'helpTabChanges']
  ];
  const current = helpUI ? helpUI.tab : 'project';
  const version = helpCache && helpCache.version ? helpCache.version : '…';
  return `<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Help and what's new">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('help', 18)}</span><div><h3>Help &amp; what's new</h3><p id="helpVersion">PyMorph Studio v${esc(version)}</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="help-tabs">${tabs.map(([id, label, domId]) => `<button type="button" class="help-tab ${current === id ? 'is-active' : ''}" id="${domId}" data-action="help-tab" data-tab="${id}">${esc(label)}</button>`).join('')}</div>
    <div class="help-content" id="helpContent">${helpContentHtml()}</div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Close</button></div>
  </div></div>`;
}

function renderHelpModal() {
  if (!helpUI) return;
  const root = $('#modalRoot');
  if (!root) return;
  root.innerHTML = helpModalHtml();
  document.body.classList.add('modal-open');
  activeModal = { type: 'plain', resolve: null };
}

function renderHelpContent() {
  if (!helpUI) return;
  const content = $('#helpContent');
  const version = $('#helpVersion');
  if (version && helpCache && helpCache.version) version.textContent = `PyMorph Studio v${helpCache.version}`;
  $$('.help-tab').forEach((btn) => btn.classList.toggle('is-active', btn.dataset.tab === helpUI.tab));
  if (content) content.innerHTML = helpContentHtml();
}

async function fetchHelpData() {
  try {
    helpCache = await api('/api/help');
    if (helpUI) { helpUI.error = ''; renderHelpContent(); }
  } catch (error) {
    if (helpUI) { helpUI.error = error.message || String(error); renderHelpContent(); }
  }
}

function openHelpModal() {
  if (!state.project) return;
  helpUI = { tab: 'project', error: '' };
  renderHelpModal();
  if (!helpCache) fetchHelpData();
}

async function loadBackups() {
  const list = document.getElementById('backupsList');
  if (!list) return;
  if (!state.path) { list.innerHTML = '<p class="field-hint">Save the project to create backups.</p>'; return; }
  const path = state.path;
  list.innerHTML = '<p class="field-hint">Loading backups…</p>';
  try {
    const data = await api(`/api/backups?path=${encodeURIComponent(path)}`);
    const target = document.getElementById('backupsList');
    if (!target || state.path !== path) return;
    const backups = Array.isArray(data.backups) ? data.backups : [];
    if (!backups.length) { target.innerHTML = '<p class="field-hint">No backups yet. Each save keeps the last 5 copies.</p>'; return; }
    target.innerHTML = backups.map((item) => `<div class="backup-row"><span class="backup-time">${esc(formatRunTime(item.created_at))}</span><span class="backup-size">${esc(formatBytes(item.size))}</span><button type="button" class="btn btn-secondary btn-sm compare-backup-btn" data-action="compare-backup" data-backup="${esc(item.name)}" data-path="${esc(path)}">Compare</button><button type="button" class="btn btn-secondary btn-sm restore-backup-btn" data-action="restore-backup" data-backup="${esc(item.name)}" data-path="${esc(path)}">Restore</button></div>`).join('');
  } catch (error) {
    const target = document.getElementById('backupsList');
    if (target && state.path === path) target.innerHTML = `<p class="field-hint">Could not load backups: ${esc(error.message || String(error))}</p>`;
  }
}

async function restoreBackupFromButton(target) {
  const name = target.dataset.backup;
  const path = target.dataset.path || state.path;
  if (!name || !path) return;
  const ok = await confirmDialog({ title: 'Restore backup?', message: 'Replace the current project file with this backup?', confirmLabel: 'Restore', danger: true });
  if (!ok) return;
  try {
    const data = await postJson('/api/backups/restore', { path, name });
    adoptState({ project: data.project, path: data.path || path, project_dir: data.project_dir || state.projectDir, paths: state.paths, results: { ok: true, results: [] } }, { selectDefault: true });
    await executeRun(false);
    toast('Backup restored.', 'success', 3600);
  } catch (error) {
    toast(`Could not restore the backup: ${error.message || String(error)}`, 'error', 5200);
  }
}

/* ---------------------------------------------------------------- Secrets key store */

function projectEnvSectionHtml() {
  const env = (secretsUI && secretsUI.env) || { available: false };
  if (!env.available) {
    return `<div class="env-section">
      <div class="form-section-row"><span class="form-section-title">Project .env file</span></div>
      <p class="field-hint">Save the project first. The .env file lives in the project folder.</p>
    </div>`;
  }
  if (env.loading) {
    return `<div class="env-section">
      <div class="form-section-row"><span class="form-section-title">Project .env file</span></div>
      <div class="loading-pane env-loading"><span class="big-spinner"></span><span>Loading .env…</span></div>
    </div>`;
  }
  if (env.loadError) {
    return `<div class="env-section">
      <div class="form-section-row"><span class="form-section-title">Project .env file</span></div>
      ${callout(esc(env.error || 'The .env file could not be loaded.'), 'warn', 'alert')}
      <p class="field-hint">Close this dialog and open Secrets again to retry. Nothing was changed.</p>
    </div>`;
  }
  const names = Array.isArray(env.names) ? env.names : [];
  return `<div class="env-section">
    <div class="form-section-row"><span class="form-section-title">Project .env file</span><span class="count-badge" id="envNamesCount">${esc(plural(names.length, 'variable', 'variables'))}</span></div>
    <p class="field-hint env-path" title="${esc(env.path || '')}">${esc(env.path || '')}</p>
    ${env.error ? callout(esc(env.error), 'warn', 'alert') : ''}
    <textarea id="envText" class="textarea code-textarea env-textarea" rows="5" placeholder="API_TOKEN=my-token&#10;SALES_DB_PASSWORD=my-password" aria-label="Project .env file contents" spellcheck="false" autocomplete="off" ${env.saving ? 'disabled' : ''}>${esc(env.text || '')}</textarea>
    <p class="field-hint">One <code>NAME=value</code> pair per line. Lines that start with <code>#</code> are comments. Values are saved as plain text in the project folder. Use <code>${'${NAME}'}</code> in connection, API, or step fields. A variable set in the app environment wins over this file.</p>
    <div class="env-actions"><span class="field-hint">${env.exists ? 'Saved file' : 'New file'}</span><button type="button" class="btn btn-secondary" id="envSave" ${env.saving ? 'disabled' : ''}>${icon('save', 15)} ${env.saving ? 'Saving…' : 'Save .env'}</button></div>
  </div>`;
}

function secretsModalHtml() {
  const ui = secretsUI;
  if (!ui) return '';
  const backendLabel = ui.backend === 'os' ? 'OS key store' : 'Local secret file (owner-only permissions)';
  const list = ui.loading
    ? '<div class="loading-pane"><span class="big-spinner"></span><span>Loading secrets…</span></div>'
    : ui.secrets.length
      ? ui.secrets.map((item) => `<div class="secret-row"><span class="secret-row-ico">${icon('key', 15)}</span><span class="secret-row-text"><strong class="secret-row-name">${esc(item.name)}</strong><span class="secret-row-meta">${item.set ? 'Stored' : 'Not set'} · ${item.backend === 'os' ? 'OS key store' : 'Local file'}${item.updated_at ? ` · ${esc(formatRunTime(item.updated_at))}` : ''}</span></span><button type="button" class="icon-btn danger-hover" data-action="secret-delete" data-name="${esc(item.name)}" title="Delete secret ${esc(item.name)}" aria-label="Delete secret ${esc(item.name)}">${icon('trash', 15)}</button></div>`).join('')
      : '<p class="field-hint">No secrets saved yet. Add a name and value below.</p>';
  return `<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Secrets">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('key', 18)}</span><div><h3>Secrets</h3><p>Keep passwords, API tokens, and keys out of project files. Secret store values are never shown after you save them.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${ui.error ? callout(esc(ui.error), 'warn', 'alert') : ''}
      <div class="form-section-row"><span class="form-section-title">Storage</span><span class="count-badge">${esc(backendLabel)}</span></div>
      <p class="field-hint" style="margin:0 0 10px">Use <code>${'${secret:NAME}'}</code> in a connection password, API token, header, or other secret field. Plain <code>${'${NAME}'}</code> still reads environment variables and <code>.env</code> files.</p>
      <div class="secret-list">${list}</div>
      <div class="form-section-row" style="margin-top:12px"><span class="form-section-title">Add or update a secret</span></div>
      <div class="field-row secret-fields">
        <div class="form-block"><label class="field-label" for="secretName">Name</label><input id="secretName" class="text-input" placeholder="SALES_DB_PASSWORD" autocomplete="off" spellcheck="false"></div>
        <div class="form-block"><label class="field-label" for="secretValue">Value</label><input id="secretValue" class="text-input" type="password" placeholder="Secret value" autocomplete="new-password" spellcheck="false"></div>
      </div>
      <p class="field-hint">Names use letters, numbers, and underscores, and start with a letter or underscore. Reusing a name replaces the stored value.</p>
      ${projectEnvSectionHtml()}
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Close</button><button type="button" class="btn btn-primary" id="secretSave">${icon('save', 15)} Save secret</button></div>
  </div></div>`;
}

function renderSecretsModal() {
  if (!secretsUI) return;
  const root = $('#modalRoot');
  if (root && !root.innerHTML.trim()) lastModalFocus = document.activeElement;
  root.innerHTML = secretsModalHtml();
  document.body.classList.add('modal-open');
  activeModal = { type: 'secrets', resolve: null };
  bindSecretsModal();
  enhanceAccessibility(root);
  const nameInput = $('#secretName');
  if (nameInput) nameInput.focus();
}

function bindSecretsModal() {
  const saveBtn = $('#secretSave');
  if (saveBtn) saveBtn.addEventListener('click', saveSecretFromModal);
  ['secretName', 'secretValue'].forEach((id) => {
    const input = document.getElementById(id);
    if (input) input.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); saveSecretFromModal(); } });
  });
  const envText = $('#envText');
  if (envText) envText.addEventListener('input', () => { if (secretsUI && secretsUI.env) secretsUI.env.text = envText.value; });
  const envSave = $('#envSave');
  if (envSave) envSave.addEventListener('click', saveProjectEnvFromModal);
}

async function refreshSecretsModal() {
  const ui = secretsUI;
  if (!ui) return;
  const projectPath = state.path || '';
  const envRequest = projectPath && ui.env && ui.env.available
    ? api(`/api/env?path=${encodeURIComponent(projectPath)}`)
    : Promise.resolve(null);
  const [secretResult, envResult] = await Promise.allSettled([api('/api/secrets'), envRequest]);
  if (secretsUI !== ui) return;
  if (secretResult.status === 'fulfilled') {
    const data = secretResult.value || {};
    ui.backend = data.backend || ui.backend || 'local';
    ui.secrets = Array.isArray(data.secrets) ? data.secrets : [];
    ui.error = '';
  } else {
    ui.error = (secretResult.reason && secretResult.reason.message) || String(secretResult.reason);
  }
  ui.loading = false;
  if (ui.env && ui.env.available) {
    if (envResult.status === 'fulfilled' && envResult.value) {
      const data = envResult.value;
      ui.env = {
        available: true, loading: false, loadError: false, saving: false,
        exists: !!data.exists, path: data.path || '', text: typeof data.text === 'string' ? data.text : '',
        names: Array.isArray(data.names) ? data.names : [], error: ''
      };
    } else {
      ui.env.loading = false;
      ui.env.loadError = true;
      ui.env.error = (envResult.reason && envResult.reason.message) || String(envResult.reason);
    }
  }
  renderSecretsModal();
}

function openSecretsModal() {
  if (!state.project) return;
  const projectPath = state.path || '';
  secretsUI = {
    loading: true, error: '', backend: '', secrets: [],
    env: projectPath
      ? { available: true, loading: true, loadError: false, saving: false, exists: false, path: '', text: '', names: [], error: '' }
      : { available: false, loading: false, loadError: false, saving: false, exists: false, path: '', text: '', names: [], error: '' }
  };
  renderSecretsModal();
  refreshSecretsModal();
}

async function saveProjectEnvFromModal() {
  const ui = secretsUI;
  if (!ui || !ui.env || !ui.env.available || ui.env.saving) return;
  const area = $('#envText');
  const text = area ? area.value : (ui.env.text || '');
  ui.env.text = text;
  ui.env.error = '';
  ui.env.saving = true;
  if (area) area.disabled = true;
  const button = $('#envSave');
  if (button) button.disabled = true;
  try {
    const data = await postJson('/api/env', { path: state.path, text });
    if (secretsUI !== ui) return;
    ui.env = {
      available: true, loading: false, loadError: false, saving: false, exists: true,
      path: data.path || ui.env.path, text: typeof data.text === 'string' ? data.text : text,
      names: Array.isArray(data.names) ? data.names : [], error: ''
    };
    toast('Saved .env.', 'success', 3200);
    renderSecretsModal();
    schedulePreview(250);
  } catch (error) {
    if (secretsUI !== ui) return;
    ui.env.saving = false;
    ui.env.error = error.message || String(error);
    toast(`Could not save .env: ${error.message || String(error)}`, 'error', 5200);
    renderSecretsModal();
  }
}

async function saveSecretFromModal() {
  if (!secretsUI) return;
  const nameEl = $('#secretName');
  const valueEl = $('#secretValue');
  const name = nameEl ? String(nameEl.value || '').trim() : '';
  const value = valueEl ? String(valueEl.value || '') : '';
  if (!name) { toast('Enter a secret name.', 'error', 3600); if (nameEl) nameEl.focus(); return; }
  if (!value) { toast('Enter a secret value.', 'error', 3600); if (valueEl) valueEl.focus(); return; }
  const button = $('#secretSave');
  if (button) button.disabled = true;
  try {
    const data = await postJson('/api/secrets/set', { name, value });
    if (secretsUI) {
      secretsUI.backend = data.backend || secretsUI.backend;
      secretsUI.secrets = Array.isArray(data.secrets) ? data.secrets : secretsUI.secrets;
      secretsUI.error = '';
    }
    toast(`Secret “${name}” saved.`, 'success', 3200);
    if (valueEl) valueEl.value = '';
  } catch (error) {
    if (secretsUI) secretsUI.error = error.message || String(error);
    toast(`Could not save the secret: ${error.message || String(error)}`, 'error', 5200);
  }
  renderSecretsModal();
}

async function deleteSecretByName(name) {
  if (!name || !secretsUI) return;
  try {
    const data = await postJson('/api/secrets/delete', { name });
    secretsUI.backend = data.backend || secretsUI.backend;
    secretsUI.secrets = Array.isArray(data.secrets) ? data.secrets : secretsUI.secrets.filter((item) => item.name !== name);
    secretsUI.error = '';
    toast(`Secret “${name}” deleted.`, 'info', 2800);
  } catch (error) {
    secretsUI.error = error.message || String(error);
  }
  renderSecretsModal();
}

/* ---------------------------------------------------------------- High contrast */

function applyContrastPreference() {
  let on = false;
  try { on = localStorage.getItem('pymorph:contrast') === '1'; } catch (error) { on = false; }
  document.body.classList.toggle('high-contrast', on);
  const btn = $('#contrastBtn');
  if (btn) {
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    btn.title = on ? 'High contrast is on' : 'High contrast is off';
  }
}

function toggleContrast() {
  const on = !document.body.classList.contains('high-contrast');
  document.body.classList.toggle('high-contrast', on);
  try { localStorage.setItem('pymorph:contrast', on ? '1' : '0'); } catch (error) { /* ignore */ }
  applyContrastPreference();
  toast(on ? 'High contrast is on.' : 'High contrast is off.', 'info', 2000);
}

/* ---------------------------------------------------------------- Project bundle and workflow guide */

function openBundleExportModal() {
  if (!state.project) return;
  if (!state.path) { toast('Save the project first to export a bundle.', 'info', 3600); return; }
  const stem = basename(state.path).replace(/\.pymorph$/i, '') || 'project';
  showModal(`<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true" aria-label="Export project bundle">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('package', 18)}</span><div><h3>Export project bundle</h3><p>Zip the project file and its data files. Secret values and <code>.env</code> files are left out.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${fieldHtml('Destination folder (optional)', `<input id="bundleDest" class="text-input" placeholder="Same folder as the project" autocomplete="off" spellcheck="false">`, `Leave blank to save <code>${esc(stem)}-bundle.zip</code> next to the project. You can also type a full folder path.`)}
      <div class="form-tip">${icon('info', 15)}<span>Files up to 50 MB each are included, up to 500 files and 200 MB in total. Export folders and hidden folders are skipped.</span></div>
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Cancel</button><button type="button" class="btn btn-primary" id="bundleExportConfirm">${icon('package', 15)} Export bundle</button></div>
  </div></div>`, { type: 'plain' });
  on('bundleExportConfirm', 'click', exportBundleFromModal);
}

async function exportBundleFromModal() {
  if (!state.path) return;
  const destEl = $('#bundleDest');
  const dest = destEl ? String(destEl.value || '').trim() : '';
  const button = $('#bundleExportConfirm');
  if (button) button.disabled = true;
  try {
    const data = await postJson('/api/bundle/export', { path: state.path, dest: dest || null });
    hideModal();
    const warnings = data.manifest && Array.isArray(data.manifest.warnings) ? data.manifest.warnings.length : (Array.isArray(data.warnings) ? data.warnings.length : 0);
    toast(`Bundle saved to ${data.path}${warnings ? ` (${plural(warnings, 'warning', 'warnings')})` : ''}.`, 'success', 5600);
  } catch (error) {
    toast(`Could not export the bundle: ${error.message || String(error)}`, 'error', 5600);
    if (button) button.disabled = false;
  }
}

function openBundleImportModal() {
  if (!state.project) return;
  const destDefault = (state.paths && (state.paths.projects || state.paths.root)) || state.projectDir || '';
  showModal(`<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true" aria-label="Import project bundle">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('package', 18)}</span><div><h3>Import project bundle</h3><p>Open a bundle made by Export project bundle. The project and its data files are unpacked into a new folder.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${fieldHtml('Bundle file (.zip)', `<div class="input-group"><input id="bundleImportPath" class="text-input" placeholder="Path to a -bundle.zip file" autocomplete="off" spellcheck="false"><button type="button" class="btn btn-secondary btn-compact" id="bundleImportBrowse">${icon('folder', 15)} Browse</button></div>`)}
      ${fieldHtml('Destination folder (optional)', `<input id="bundleImportDest" class="text-input" value="${esc(destDefault)}" placeholder="Default projects folder" autocomplete="off" spellcheck="false">`, 'The bundle unpacks into a new folder inside this folder. Existing files are never overwritten.')}
      <div class="form-tip">${icon('info', 15)}<span>Secrets are not in a bundle. After import, set passwords and API tokens again or add them in <strong>Secrets</strong>.</span></div>
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Cancel</button><button type="button" class="btn btn-primary" id="bundleImportConfirm">${icon('upload', 15)} Import bundle</button></div>
  </div></div>`, { type: 'plain' });
  const browse = $('#bundleImportBrowse');
  if (browse) browse.addEventListener('click', async () => {
    const picked = await openFileBrowser({ mode: 'file', title: 'Choose a project bundle', exts: ['.zip'], startDir: state.projectDir || state.paths.root || '', baseDir: null, allowUpload: false });
    if (picked) {
      if (!$('#bundleImportConfirm')) {
        await confirmAndImportBundle(picked, destDefault);
        return;
      }
      const input = $('#bundleImportPath');
      if (input) input.value = picked;
    }
  });
  on('bundleImportConfirm', 'click', () => {
    const pathEl = $('#bundleImportPath');
    const bundlePath = pathEl ? String(pathEl.value || '').trim() : '';
    if (!bundlePath) { toast('Choose a bundle file (.zip).', 'error', 3400); if (pathEl) pathEl.focus(); return; }
    const destValue = $('#bundleImportDest') ? String($('#bundleImportDest').value || '').trim() : '';
    const fallbackDest = (state.paths && (state.paths.projects || state.paths.root)) || state.projectDir || '';
    if (!destValue && !fallbackDest) { toast('Enter a destination folder for the imported project.', 'error', 3600); return; }
    confirmAndImportBundle(bundlePath, destValue || fallbackDest);
  });
}

async function confirmAndImportBundle(bundlePath, destFolder) {
  const button = $('#bundleImportConfirm');
  if (button) button.disabled = true;
  try {
    const data = await postJson('/api/bundle/import', { bundle_path: bundlePath, dest_folder: destFolder || null });
    hideModal();
    if (data.project_path) await openProjectByPath(data.project_path);
    toast(`Imported “${data.name || 'project'}” to ${data.project_dir || data.project_path}.`, 'success', 5600);
  } catch (error) {
    toast(`Could not import the bundle: ${error.message || String(error)}`, 'error', 5600);
    if (button) button.disabled = false;
  }
}

function openWorkflowDocsModal() {
  if (!state.project) return;
  showModal(`<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true" aria-label="Export workflow guide">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('fileText', 18)}</span><div><h3>Export workflow guide</h3><p>Write a Markdown page with the project description, parameters, connections, and every step. Secret values are masked.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${fieldHtml('Save as (optional)', `<input id="workflowDocsPath" class="text-input" placeholder="workflow.md next to the project" autocomplete="off" spellcheck="false">`, 'Leave blank to save <code>&lt;project&gt;-workflow.md</code> in the project folder.')}
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Cancel</button><button type="button" class="btn btn-primary" id="workflowDocsConfirm">${icon('fileText', 15)} Export guide</button></div>
  </div></div>`, { type: 'plain' });
  on('workflowDocsConfirm', 'click', exportWorkflowDocsFromModal);
}

async function exportWorkflowDocsFromModal() {
  const pathEl = $('#workflowDocsPath');
  const outPath = pathEl ? String(pathEl.value || '').trim() : '';
  const button = $('#workflowDocsConfirm');
  if (button) button.disabled = true;
  try {
    const data = await postJson('/api/workflow-docs', { project: state.project, project_dir: state.projectDir || null, path: outPath || null });
    hideModal();
    toast(`Workflow guide saved to ${data.path}.`, 'success', 5600);
  } catch (error) {
    toast(`Could not export the workflow guide: ${error.message || String(error)}`, 'error', 5600);
    if (button) button.disabled = false;
  }
}

/* ---------------------------------------------------------------- Backup compare */

function formatDiffValue(value) {
  let text;
  if (value === undefined) text = '(not set)';
  else if (value === null) text = 'null';
  else if (typeof value === 'string') text = value === '' ? '(empty)' : value;
  else if (typeof value === 'object') { try { text = JSON.stringify(value); } catch (error) { text = String(value); } }
  else text = String(value);
  return text.length > 140 ? `${text.slice(0, 140)}…` : text;
}

function diffChangeLines(changes) {
  return (Array.isArray(changes) ? changes : []).map((change) => `<div class="diff-change-line"><code>${esc(change.field || change.key || 'value')}</code><span class="diff-before">${esc(formatDiffValue(change.before))}</span><span class="diff-arrow">→</span><span class="diff-after">${esc(formatDiffValue(change.after))}</span></div>`).join('');
}

function backupDiffSectionHtml(title, section, itemNoun) {
  if (!section) return '';
  const added = Array.isArray(section.added) ? section.added : [];
  const removed = Array.isArray(section.removed) ? section.removed : [];
  const changed = Array.isArray(section.changed) ? section.changed : [];
  if (!added.length && !removed.length && !changed.length) return '';
  const labelOf = (item) => item.name || item.id || item.field || `${itemNoun} ${item.type || ''}`.trim() || itemNoun;
  let html = `<div class="diff-section backup-diff-section"><h4>${esc(title)}</h4>`;
  if (added.length) html += `<div class="diff-line diff-added"><strong>Added:</strong> ${added.map((item) => esc(labelOf(item))).join(', ')}</div>`;
  if (removed.length) html += `<div class="diff-line diff-removed"><strong>Removed:</strong> ${removed.map((item) => esc(labelOf(item))).join(', ')}</div>`;
  changed.forEach((item) => {
    html += `<div class="backup-change-card"><div class="backup-change-title">${esc(labelOf(item))}${item.type ? ` <span class="field-hint">(${esc(item.type)})</span>` : ''}</div>${diffChangeLines(item.changes || item.fields || [])}</div>`;
  });
  return `${html}</div>`;
}

function backupCompareHtml(data, path) {
  const diff = data.diff || {};
  const backup = data.backup || {};
  const steps = diff.steps || {};
  const head = `<div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('history', 18)}</span><div><h3>Compare backup</h3><p>Saved ${esc(formatRunTime(backup.created_at))} · ${esc(formatBytes(backup.size))} — compared with the current saved project. “Before” is the backup; “after” is now.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>`;
  let body = '';
  if (data.identical || diff.identical) {
    body = callout('This backup matches the current project. There are no changes to review.', 'info', 'check');
  } else {
    const addedSteps = Array.isArray(steps.added) ? steps.added : [];
    const removedSteps = Array.isArray(steps.removed) ? steps.removed : [];
    const changedSteps = Array.isArray(steps.changed) ? steps.changed : [];
    body += `<div class="diff-tiles"><div class="diff-tile"><span class="diff-tile-num">${formatInt(addedSteps.length)}</span><span>Steps added</span></div><div class="diff-tile"><span class="diff-tile-num">${formatInt(removedSteps.length)}</span><span>Steps removed</span></div><div class="diff-tile"><span class="diff-tile-num">${formatInt(changedSteps.length)}</span><span>Steps changed</span></div></div>`;
    if (addedSteps.length) body += `<div class="diff-section backup-diff-section"><h4>Steps added</h4>${addedSteps.map((item) => `<div class="diff-line diff-added"><strong>${esc(item.name || 'Step')}</strong> <span class="field-hint">${esc(item.type || '')}</span></div>`).join('')}</div>`;
    if (removedSteps.length) body += `<div class="diff-section backup-diff-section"><h4>Steps removed</h4>${removedSteps.map((item) => `<div class="diff-line diff-removed"><strong>${esc(item.name || 'Step')}</strong> <span class="field-hint">${esc(item.type || '')}</span></div>`).join('')}</div>`;
    if (changedSteps.length) {
      body += `<div class="diff-section backup-diff-section"><h4>Steps changed</h4>${changedSteps.map((item) => `<div class="backup-change-card"><div class="backup-change-title">${esc(item.name || 'Step')} <span class="field-hint">(${esc(item.type || 'step')})</span></div>${diffChangeLines(item.fields || [])}${diffChangeLines(item.config || [])}</div>`).join('')}</div>`;
    }
    if (steps.order_changed) body += callout('The order of the common steps changed.', 'info');
    const scalar = [];
    if (diff.name) scalar.push({ field: 'name', before: diff.name.before, after: diff.name.after });
    if (diff.description) scalar.push({ field: 'description', before: diff.description.before, after: diff.description.after });
    if (scalar.length) body += `<div class="diff-section backup-diff-section"><h4>Project details</h4><div class="backup-change-card">${diffChangeLines(scalar)}</div></div>`;
    body += backupDiffSectionHtml('Parameters', diff.params, 'parameter');
    body += backupDiffSectionHtml('Database connections', diff.connections, 'connection');
    body += backupDiffSectionHtml('API connections', diff.api_connections, 'API connection');
    body += backupDiffSectionHtml('Workflow groups', diff.groups, 'group');
    body += backupDiffSectionHtml('Canvas notes', diff.notes, 'note');
    if (!body) body = callout('No detailed changes were reported.', 'info');
  }
  const foot = `<div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Close</button><button type="button" class="btn btn-primary" data-action="restore-backup" data-backup="${esc(backup.name || '')}" data-path="${esc(path || '')}">${icon('history', 15)} Restore this backup</button></div>`;
  return `<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Compare backup">${head}<div class="modal-body">${body}</div>${foot}</div></div>`;
}

async function compareBackupFromButton(target) {
  const name = target.dataset.backup;
  const path = target.dataset.path || state.path;
  if (!name || !path) return;
  showModal(`<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Compare backup"><div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('history', 18)}</span><div><h3>Compare backup</h3><p>Checking what changed…</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div><div class="modal-body"><div class="loading-pane"><span class="big-spinner"></span><span>Comparing backup…</span></div></div></div></div>`, { type: 'plain' });
  try {
    const data = await postJson('/api/backups/compare', { path, name });
    if (!activeModal) return;
    const root = $('#modalRoot');
    root.innerHTML = backupCompareHtml(data, path);
    enhanceAccessibility(root);
    focusModal();
  } catch (error) {
    if (!activeModal) return;
    const root = $('#modalRoot');
    root.innerHTML = `<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true" aria-label="Compare backup"><div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon danger">${icon('alert', 18)}</span><div><h3>Could not compare the backup</h3></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div><div class="modal-body">${callout(esc(error.message || String(error)), 'warn', 'alert')}</div><div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Close</button></div></div></div>`;
  }
}

const PROJECT_TEMPLATES = [
  { id: 'blank', name: 'Blank project', description: 'Start with an empty workflow and add your own steps.' },
  { id: 'csv_clean', name: 'CSV clean and export', description: 'Load orders.csv, keep paid orders, choose the main columns, sort by date, and export a clean CSV.', build: () => ({
    name: 'Clean orders', description: 'Load examples/data/orders.csv, keep paid orders, choose the main columns, sort by date, and export a CSV.', params: [], connections: [], api_connections: [], groups: [], notes: [],
    steps: [
      { id: 'tpl_src', type: 'source', name: 'Load orders.csv', config: { path: 'examples/data/orders.csv', format: 'auto', delimiter: ',', encoding: '', sheet: '', record_path: '', row_path: '', flatten: false, columns: '', limit: '', incremental_column: '', incremental_initial: '' } },
      { id: 'tpl_flt', type: 'filter', name: 'Keep paid orders', config: { match: 'all', case_sensitive: false, conditions: [{ column: 'status', op: 'eq', value: 'Paid' }] } },
      { id: 'tpl_sel', type: 'select', name: 'Choose columns', config: { columns: ['order_id', 'order_date', 'region', 'product', 'units', 'unit_price'] } },
      { id: 'tpl_srt', type: 'sort', name: 'Sort by date', config: { keys: [{ column: 'order_date', direction: 'desc' }] } },
      { id: 'tpl_exp', type: 'export', name: 'Export clean CSV', config: { path: 'exports/clean_orders.csv', format: 'csv', delimiter: ',', auto_export: true } }
    ]
  }) },
  { id: 'sales_summary', name: 'Regional sales summary', description: 'Load orders.csv, keep paid orders, add revenue, summarize by region, and export a CSV.', build: () => ({
    name: 'Regional sales summary', description: 'Load examples/data/orders.csv, keep paid orders, add revenue, summarize by region, and export a CSV.', params: [], connections: [], api_connections: [], groups: [], notes: [],
    steps: [
      { id: 'tpl_src', type: 'source', name: 'Load orders.csv', config: { path: 'examples/data/orders.csv', format: 'auto', delimiter: ',', encoding: '', sheet: '', record_path: '', row_path: '', flatten: false, columns: '', limit: '', incremental_column: '', incremental_initial: '' } },
      { id: 'tpl_flt', type: 'filter', name: 'Keep paid orders', config: { match: 'all', case_sensitive: false, conditions: [{ column: 'status', op: 'eq', value: 'Paid' }] } },
      { id: 'tpl_rev', type: 'derive', name: 'Add revenue', config: { column: 'revenue', expression: '[units] * [unit_price]', type: 'auto' } },
      { id: 'tpl_agg', type: 'aggregate', name: 'Summarize by region', config: { group_by: ['region'], aggregations: [{ column: 'revenue', op: 'sum', as: 'revenue_sum' }, { column: 'units', op: 'sum', as: 'units_sum' }] } },
      { id: 'tpl_exp', type: 'export', name: 'Export summary CSV', config: { path: 'exports/regional_sales.csv', format: 'csv', delimiter: ',', auto_export: true } }
    ]
  }) }
];

function openNewProjectModal() {
  if (!state.project) return;
  showModal(`<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="New project">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('filePlus', 18)}</span><div><h3>New project</h3><p>Pick a starting point. You can change every step and setting after.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body"><div class="template-grid" id="templateGrid">${PROJECT_TEMPLATES.map((template) => `<button type="button" class="template-card" data-action="choose-template" data-template="${esc(template.id)}"><strong>${esc(template.name)}</strong><span>${esc(template.description)}</span></button>`).join('')}</div></div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Cancel</button></div>
  </div></div>`, { type: 'plain' });
}

async function applyProjectTemplate(id) {
  const template = PROJECT_TEMPLATES.find((item) => item.id === id);
  if (!template || typeof template.build !== 'function') return;
  if (!(await discardIfDirty())) return;
  const project = ensureProjectMeta(template.build());
  state.project = project;
  state.path = '';
  state.projectDir = (state.paths && state.paths.root) || state.projectDir || '';
  state.savedSnapshot = JSON.stringify(project);
  state.dirty = false;
  state.undoStack = [];
  state.redoStack = [];
  state.undoBase = state.savedSnapshot;
  state.lastEditAt = 0;
  state.search = '';
  state.stepSearch = '';
  state.previewSort = null;
  state.cellSelection = null;
  state.runParams = null;
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  const stepSearchEl = $('#stepSearch');
  if (stepSearchEl) stepSearchEl.value = '';
  state.selectedId = pickDefaultStep();
  clearDraft();
  hideModal();
  saveDraftNow();
  renderAll();
  executeRun(false);
  toast(`Started “${template.name}”.`, 'success', 3200);
}

function openGroupModal() {
  if (!state.project) return;
  const steps = state.project.steps || [];
  if (!steps.length) { toast('Add steps first, then group them.', 'info', 2800); return; }
  const items = steps.map((step, i) => ({ value: step.id, label: `${i + 1}. ${step.name || metaFor(step.type).label}` }));
  showModal(`<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true" aria-label="Add workflow group">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('columns', 18)}</span><div><h3>Add group</h3><p>Give a range of steps a label and a colored box.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${fieldHtml('Group name', '<input id="groupName" class="text-input" maxlength="60" placeholder="Clean and prepare" autocomplete="off" spellcheck="false">')}
      <div class="field-row">${fieldHtml('From step', selectHtml('groupFrom', items, steps[0].id))}${fieldHtml('To step', selectHtml('groupTo', items, steps[steps.length - 1].id))}</div>
      ${fieldHtml('Color', selectHtml('groupColor', [{ value: 'blue', label: 'Blue' }, { value: 'teal', label: 'Teal' }, { value: 'amber', label: 'Amber' }, { value: 'purple', label: 'Purple' }, { value: 'slate', label: 'Slate' }], 'blue'))}
      <p class="field-hint">All steps from From to To go into the group, in workflow order. A step can be in one group.</p>
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Cancel</button><button type="button" class="btn btn-primary" id="saveGroupBtn">${icon('check', 15)} Create group</button></div>
  </div></div>`, { type: 'plain' });
  on('saveGroupBtn', 'click', createGroupFromModal);
  const nameInput = $('#groupName');
  if (nameInput) {
    nameInput.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); createGroupFromModal(); } });
    nameInput.focus();
  }
}

function createGroupFromModal() {
  if (!state.project) return;
  const name = String(($('#groupName') || {}).value || '').trim();
  const fromId = ($('#groupFrom') || {}).value;
  const toId = ($('#groupTo') || {}).value;
  const color = groupColor(($('#groupColor') || {}).value || 'blue');
  if (!name) { toast('Enter a group name.', 'error', 3000); return; }
  const steps = state.project.steps || [];
  const from = steps.findIndex((step) => step.id === fromId);
  const to = steps.findIndex((step) => step.id === toId);
  if (from < 0 || to < 0) { toast('Choose a From step and a To step.', 'error', 3000); return; }
  if (from > to) { toast('Choose a From step that comes before the To step.', 'error', 3600); return; }
  const stepIds = steps.slice(from, to + 1).map((step) => step.id);
  ensureProjectMeta();
  const selected = new Set(stepIds);
  state.project.groups = (state.project.groups || []).map((group) => ({ ...group, step_ids: (group.step_ids || []).filter((id) => !selected.has(id)) })).filter((group) => group.step_ids.length > 0);
  state.project.groups.push({ id: genGroupId(), name, color, step_ids: stepIds, collapsed: false });
  markDirty();
  hideModal();
  renderAll();
  toast(`Added group “${name}”.`, 'success', 2600);
}

function toggleGroup(id) {
  if (!state.project) return;
  ensureProjectMeta();
  const group = (state.project.groups || []).find((item) => item.id === id);
  if (!group) return;
  group.collapsed = !group.collapsed;
  markDirty();
  renderAll();
}

function deleteGroup(id) {
  if (!state.project) return;
  ensureProjectMeta();
  state.project.groups = (state.project.groups || []).filter((item) => item.id !== id);
  markDirty();
  renderAll();
  toast('Group removed. Steps stay in the workflow.', 'info', 2500);
}

function addFlowNote() {
  if (!state.project) return;
  ensureProjectMeta();
  const note = { id: `note_${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-3)}`, text: '' };
  state.project.notes.push(note);
  markDirty();
  renderFlowNotes();
  const input = $(`#flowNotes textarea[data-note-id="${note.id}"]`);
  if (input) input.focus();
}

/* ---------------------------------------------------------------- Running and selecting */

function schedulePreview(delay = 320) {
  if (state.previewTimer) clearTimeout(state.previewTimer);
  state.previewPending = true;
  updateRunState();
  state.previewTimer = setTimeout(() => {
    state.previewTimer = null;
    executeRun(false);
  }, delay);
}

function runParamDefinitions() {
  const raw = state.project && Array.isArray(state.project.params) ? state.project.params : [];
  return raw.filter((item) => item && String(item.name || '').trim() !== '');
}

function openRunParamsModal() {
  if (!state.project || state.running) return;
  const params = runParamDefinitions();
  if (!params.length) { executeRun(true); return; }
  const fields = params.map((item, index) => `<div class="form-block">
    <label class="field-label" for="runParam-${index}">${esc(item.name)}</label>
    <input id="runParam-${index}" class="text-input run-param-input" data-name="${esc(item.name)}" value="${esc(item.default ?? '')}" placeholder="Value for this run" autocomplete="off" spellcheck="false">
    ${item.description ? `<p class="field-hint">${esc(item.description)}</p>` : ''}
  </div>`).join('');
  showModal(`<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true" aria-label="Run with parameters">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('play', 18)}</span><div><h3>Run workflow</h3><p>Set parameter values for this run. Values are not saved to the project.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body"><div id="runParamError" class="fb-error" role="alert" style="margin:0 0 10px"></div>${fields}<p class="field-hint">These values replace <code>${'${name}'}</code> in step settings for this run only.</p></div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" data-action="modal-close">Cancel</button><button type="button" class="btn btn-primary" id="runParamsGo">${icon('play', 15)} Run</button></div>
  </div></div>`, { type: 'run-params' });
  const submit = () => {
    const values = {};
    let missing = null;
    $$('.run-param-input').forEach((input) => {
      values[input.dataset.name] = input.value;
      if (!String(input.value || '').trim() && !missing) missing = input;
    });
    const errorEl = $('#runParamError');
    if (missing) {
      const message = `Enter a value for required parameter '${missing.dataset.name}'.`;
      if (errorEl) { errorEl.textContent = message; errorEl.className = 'fb-error show'; }
      toast(message, 'error', 3600);
      missing.focus();
      return;
    }
    hideModal();
    executeRun(true, { params: values });
  };
  const go = $('#runParamsGo');
  if (go) go.addEventListener('click', submit);
  $$('.run-param-input').forEach((input) => input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') { event.preventDefault(); submit(); }
  }));
  if (go) go.focus();
}

function runGuardErrors() {
  const errors = [];
  const results = (state.run && Array.isArray(state.run.results)) ? state.run.results : [];
  results.forEach((result) => {
    if (!result || result.status !== 'error') return;
    const step = state.project.steps.find((item) => item.id === result.id);
    if (step && step.disabled) return;
    errors.push(`${result.name || 'Step'}: ${compactError(result.error || 'This step failed.')}`);
  });
  return errors;
}

function showRunProgress(visible, percent = 0, message = 'Running…') {
  const box = $('#runProgress');
  const bar = $('#runProgressBar');
  const text = $('#runProgressText');
  if (!box) return;
  box.hidden = !visible;
  if (!visible) return;
  if (bar) bar.style.width = `${Math.max(0, Math.min(100, Number(percent) || 0))}%`;
  if (text) text.textContent = message;
}

function startRunProgressPolling(runId, seq) {
  stopRunProgressPolling();
  showRunProgress(true, 0, 'Running…');
  const timer = setInterval(async () => {
    if (seq !== state.runSeq || state.runProgressTimer !== timer) return;
    try {
      const info = await api(`/api/run-progress?id=${encodeURIComponent(runId)}`);
      // The run can finish while a poll is in flight; do not show the bar again.
      if (seq !== state.runSeq || !info || state.runProgressTimer !== timer) return;
      const total = Number(info.total || 0);
      const done = Number(info.done || 0);
      const rawPercent = Number(info.percent);
      const percent = Number.isFinite(rawPercent) ? rawPercent : (total ? Math.min(100, Math.round((done / total) * 100)) : 0);
      const stepNumber = total ? Math.min(total, done + 1) : 1;
      const label = total ? `Running step ${stepNumber} of ${total}${info.name ? `: ${info.name}` : ''}…` : 'Running…';
      showRunProgress(true, percent, label);
    } catch (error) { /* progress is best-effort */ }
  }, 200);
  state.runProgressTimer = timer;
}

function stopRunProgressPolling() {
  if (state.runProgressTimer) { clearInterval(state.runProgressTimer); state.runProgressTimer = null; }
  showRunProgress(false);
}

async function executeRun(isRun, options = {}) {
  if (!state.project) return;
  if (isRun && state.running) return;
  if (state.previewTimer) { clearTimeout(state.previewTimer); state.previewTimer = null; }
  const explicitParams = options && options.params && typeof options.params === 'object' ? options.params : null;
  let force = !!(options && options.force);
  if (isRun && !force) {
    const errors = runGuardErrors();
    if (errors.length) {
      const lines = errors.slice(0, 5).map((item) => `• ${item}`).join('\n');
      const extra = errors.length > 5 ? `\n• +${errors.length - 5} more` : '';
      const ok = await confirmDialog({
        title: 'Run workflow with errors?',
        message: `Steps with errors:\n${lines}${extra}\n\nFix the steps first, or choose Run anyway.`,
        confirmLabel: 'Run anyway', danger: true
      });
      if (!ok) return;
      force = true;
    }
  }
  if (isRun) state.runParams = explicitParams;
  const runParams = explicitParams || state.runParams;
  const seq = ++state.runSeq;
  const runId = `run-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  if (isRun) { state.running = true; updateRunButton(); startRunProgressPolling(runId, seq); }
  state.previewPending = true;
  updateRunState();
  let accepted = false;
  let data = null;
  try {
    const payload = {
      project: state.project, project_dir: state.projectDir || null, preview_limit: state.previewLimit, project_path: state.path || null, run_id: runId
    };
    if (runParams) payload.params = runParams;
    if (isRun && force) payload.force = true;
    data = await postJson(isRun ? '/api/run' : '/api/preview', payload);
    if (seq === state.runSeq) {
      accepted = true;
      applyRun(data);
      state.previewPending = false;
      renderSidebar();
      renderFlow(false);
      renderPreview();
      updateRunState();
      updateInspectorStatus();
      updateDirtyUI();
    }
  } catch (error) {
    if (seq === state.runSeq) {
      state.previewPending = false;
      updateRunState();
      updateInspectorStatus();
      toast(`${isRun ? 'Run' : 'Live preview'} failed: ${error.message || 'unknown error'}`, 'error', 5200);
    }
  } finally {
    if (isRun) { state.running = false; updateRunButton(); stopRunProgressPolling(); }
  }
  if (!isRun || !accepted || !data) return;
  if (!data.step_count) {
    toast('Nothing to run yet. Add a step first.', 'info', 3000);
    return;
  }
  if (data.ok) {
    if (data.exported && data.exported.length === 1) {
      const first = data.exported[0];
      if (first.kind === 'api') toast(`Run complete — sent ${plural(first.rows, 'row', 'rows')} to ${first.target || ''}`, 'success', 5600);
      else toast(`Run complete — wrote ${plural(first.rows, 'row', 'rows')} to ${first.kind === 'database' ? 'table ' : ''}${first.path || first.target || ''}`, 'success', 5600);
    } else if (data.exported && data.exported.length > 1) {
      const totalRows = data.exported.reduce((sum, item) => sum + Number(item.rows || 0), 0);
      toast(`Run complete — finished ${data.exported.length} exports (${plural(totalRows, 'row', 'rows')} in total)`, 'success', 5600);
    } else {
      toast(`Run complete — ${plural(data.step_count, 'step', 'steps')} ran. No files or tables were written.`, 'success', 4200);
    }
  } else {
    const count = Number(data.error_count || 0);
    toast(`Run finished with ${count} ${count === 1 ? 'error' : 'errors'}. Check the highlighted ${count === 1 ? 'step' : 'steps'}.`, 'error', 5200);
    const failing = (data.results || []).find((result) => result.status === 'error');
    if (failing && state.selectedId !== failing.id) selectStep(failing.id);
  }
}

function selectProjectOverview() {
  if (!state.project) return;
  state.selectedId = null;
  state.selectedIds = new Set();
  state.previewSort = null;
  state.cellSelection = null;
  renderSidebar();
  renderFlow(false);
  renderInspector();
  renderPreview();
}

function renderMultiSelectInspector() {
  const project = state.project;
  const head = $('#inspectorHead');
  const scroll = $('#inspectorScroll');
  const selected = project.steps.filter((step) => state.selectedIds.has(step.id));
  const allOff = selected.length > 0 && selected.every((step) => step.disabled);
  head.innerHTML = `<div class="insp-head">
    <div class="insp-title-row">
      <span class="insp-type-badge">${icon('columns', 18)}</span>
      <div class="insp-title-text"><div class="eyebrow">SELECTION</div><h2>${selected.length} steps selected</h2></div>
    </div>
  </div>`;
  scroll.innerHTML = `
    <div class="form-block multi-select-panel">
      <p class="field-hint">Use Ctrl+click or Shift+click on step cards or sidebar steps to add or remove them. Bulk actions apply to all selected steps.</p>
      <div class="multi-select-list">${selected.map((step, i) => `<div class="multi-select-row">      <span class="multi-select-num">${String(stepIndex(step) + 1).padStart(2, '0')}</span><span class="multi-select-ico" style="color:${metaFor(step.type).color};background:${metaFor(step.type).bg}">${icon(metaFor(step.type).icon, 14)}</span><span class="multi-select-name">${esc(step.name || metaFor(step.type).label)}</span>${step.disabled ? '<span class="multi-select-off">Off</span>' : ''}</div>`).join('')}</div>
      <button type="button" class="btn btn-secondary btn-block" data-action="multi-duplicate">${icon('copy', 15)} Duplicate selected steps</button>
      <button type="button" class="btn btn-secondary btn-block" data-action="multi-toggle">${icon('check', 15)} ${allOff ? 'Turn selected steps on' : 'Turn selected steps off'}</button>
      <button type="button" class="btn btn-secondary btn-block danger-hover" data-action="multi-delete">${icon('trash', 15)} Delete selected steps</button>
      <button type="button" class="btn btn-ghost btn-block" data-action="multi-clear">Clear selection</button>
    </div>`;
  updateInspectorStatus();
  scroll.scrollTop = 0;
  enhanceAccessibility();
}

function clearMultiSelect() {
  if (!(state.selectedIds instanceof Set) || !state.selectedIds.size) return;
  state.selectedIds = new Set();
  renderSidebar();
  renderFlow(false);
  renderInspector();
}

function toggleMultiSelect(id) {
  if (!state.project) return;
  if (!state.project.steps.some((step) => step.id === id)) return;
  if (!(state.selectedIds instanceof Set)) state.selectedIds = new Set();
  const set = state.selectedIds;
  if (set.has(id)) {
    set.delete(id);
    if (!set.size) { state.selectedId = id; renderSidebar(); renderFlow(false); renderInspector(); return; }
  } else {
    if (!set.size && state.selectedId && state.selectedId !== id) set.add(state.selectedId);
    set.add(id);
  }
  state.selectedId = set.has(id) ? id : Array.from(set)[set.size - 1];
  renderSidebar();
  renderFlow(false);
  renderInspector();
}

function multiDuplicateSteps() {
  if (!state.project || !(state.selectedIds instanceof Set)) return;
  const ids = new Set(state.selectedIds);
  const steps = state.project.steps;
  const copies = [];
  steps.forEach((step) => {
    if (!ids.has(step.id)) return;
    const copy = clone(step);
    copy.id = genStepId();
    copy.name = uniqueStepName(`${step.name || metaFor(step.type).label} copy`);
    copies.push({ after: step.id, copy });
  });
  if (!copies.length) return;
  copies.forEach(({ after, copy }) => {
    const at = steps.findIndex((step) => step.id === after);
    if (at >= 0) steps.splice(at + 1, 0, copy);
  });
  state.selectedIds = new Set();
  state.selectedId = copies[copies.length - 1].copy.id;
  markDirty();
  renderAll();
  executeRun(false);
  toast(`Duplicated ${plural(copies.length, 'step', 'steps')}.`, 'success', 2600);
}

function multiToggleSteps() {
  if (!state.project || !(state.selectedIds instanceof Set)) return;
  const steps = state.project.steps.filter((step) => state.selectedIds.has(step.id));
  if (!steps.length) return;
  const disable = steps.some((step) => !step.disabled);
  steps.forEach((step) => {
    if (disable) step.disabled = true;
    else delete step.disabled;
  });
  markDirty();
  renderAll();
  executeRun(false);
  toast(`${disable ? 'Turned off' : 'Turned on'} ${plural(steps.length, 'step', 'steps')}.`, 'info', 2400);
}

async function multiDeleteSteps() {
  if (!state.project || !(state.selectedIds instanceof Set) || state.selectedIds.size < 2) return;
  const ids = new Set(state.selectedIds);
  const count = ids.size;
  const ok = await confirmDialog({
    title: `Delete ${count} steps?`,
    message: `Delete the ${count} selected steps? Later steps that use them may need another table.`,
    confirmLabel: 'Delete steps', danger: true
  });
  if (!ok) return;
  const steps = state.project.steps;
  const firstIndex = steps.findIndex((step) => ids.has(step.id));
  state.project.steps = steps.filter((step) => !ids.has(step.id));
  state.selectedIds = new Set();
  state.selectedId = state.project.steps.length ? state.project.steps[Math.min(Math.max(firstIndex, 0), state.project.steps.length - 1)].id : null;
  markDirty();
  renderAll();
  executeRun(false);
  toast(`Deleted ${plural(count, 'step', 'steps')}.`, 'info', 2400);
}

function selectStep(id, { scroll = true } = {}) {
  const step = state.project && state.project.steps.find((item) => item.id === id);
  if (!step) return;
  state.selectedIds = new Set();
  if (id === state.selectedId) { renderFlow(scroll); return; }
  state.selectedId = id;
  state.search = '';
  state.previewSort = null;
  state.cellSelection = null;
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  renderSidebar();
  renderFlow(scroll);
  renderInspector();
  renderPreview();
}

/* ---------------------------------------------------------------- Adding and editing steps */

function pickReferenceStep(index, { preferSource = true } = {}) {
  const steps = state.project.steps;
  const earlier = steps.slice(0, index);
  if (!earlier.length) return '';
  const previous = steps[index - 1];
  let candidates = earlier.filter((step) => !previous || step.id !== previous.id);
  if (!candidates.length) candidates = earlier;
  const sources = candidates.filter((step) => step.type === 'source');
  const pool = preferSource && sources.length ? sources : candidates;
  return pool[pool.length - 1].id;
}

function defaultExportConfig() {
  const slug = slugify(state.project.name) || 'export';
  const taken = state.project.steps.filter((step) => step.type === 'export').map((step) => String((step.config || {}).path || ''));
  let counter = 1;
  let relative;
  do {
    const fileName = counter === 1 ? `${slug}.csv` : `${slug}-${counter}.csv`;
    relative = `exports/${fileName}`;
    counter += 1;
  } while (taken.some((path) => path === relative || path.endsWith(`/${relative}`)));
  const path = state.path ? relative : joinPath(state.projectDir || state.paths.root || '', relative);
  return { path, format: 'csv', delimiter: ',', auto_export: true };
}

function defaultConfigFor(type, index) {
  const columns = inputColumnsAt(index);
  if (type === 'source') return { path: '', format: 'auto', delimiter: ',', encoding: '', sheet: '', record_path: '', row_path: '', flatten: false, columns: '', limit: '', incremental_column: '', incremental_initial: '' };
  if (type === 'database') {
    const first = (state.project.connections || [])[0];
    return { connection: first ? first.id : '', mode: 'table', schema: '', table: '', query: '' };
  }
  if (type === 'api') return defaultApiConfig();
  if (type === 'filter') return { match: 'all', case_sensitive: false, conditions: [] };
  if (type === 'select') return { columns: [...columns] };
  if (type === 'rename') return { renames: [] };
  if (type === 'derive') return { column: 'new_column', expression: '', type: 'auto' };
  if (type === 'sql') return { query: 'SELECT * FROM input' };
  if (type === 'pivot') return { row_keys: [], column: '', value_column: '', agg: 'sum' };
  if (type === 'unpivot') return { keep: [], value_columns: [], variable_name: 'variable', value_name: 'value' };
  if (type === 'sort') return { keys: columns.length ? [{ column: columns[0], direction: 'asc' }] : [] };
  if (type === 'aggregate') {
    return {
      group_by: columns.length ? [columns[0]] : [],
      aggregations: columns.length ? [{ column: columns[0], op: 'sum', as: `${columns[0]}_sum` }] : [{ column: '*', op: 'count', as: 'row_count' }]
    };
  }
  if (type === 'join') {
    const config = { right_step: pickReferenceStep(index), how: 'left', left_on: [], right_on: [], suffix: '_right' };
    ensureJoinKeys(config, columns, columnsForStep(config.right_step));
    return config;
  }
  if (type === 'union') return { other_step: pickReferenceStep(index), strategy: 'by_name' };
  if (type === 'dedupe') return { keep: 'first', subset: [] };
  if (type === 'split') return { column: columns[0] || '', delimiter: ',', keep_original: false, trim: true };
  if (type === 'merge') return { columns: columns.length >= 2 ? [columns[0], columns[1]] : columns.slice(0, 1), separator: ' ', target: 'merged', keep_original: false };
  if (type === 'date') return { column: columns[0] || '', input_format: '', output_format: 'yyyy-MM-dd', target: '' };
  if (type === 'top_n') return { count: 10, column: columns[0] || '', direction: 'desc', group_by: [] };
  if (type === 'date_math') return { column: columns[0] || '', mode: 'shift', unit: 'days', amount: 7, other_column: columns[1] || columns[0] || '', target: '' };
  if (type === 'regex_extract') return { column: columns[0] || '', pattern: '', group: 1, ignore_case: false, target: '' };
  if (type === 'fill_empty') return { columns: [], method: 'value', value: '', source_column: columns[0] || '' };
  if (type === 'rank') return { mode: 'row_number', column: columns[0] || '', direction: 'desc', group_by: [], target: 'rank' };
  if (type === 'running_total') return { column: columns[0] || '', group_by: [], target: '' };
  if (type === 'clean_text') return { columns: [], trim: true, collapse_spaces: true, case: 'none', find: '', replace: '' };
  if (type === 'plugin') return { path: '', function: 'transform', params: {} };
  if (type === 'check') return { checks: [{ type: 'row_count', op: 'gte', value: 1 }] };
  if (type === 'export') return defaultExportConfig();
  if (type === 'db_export') {
    const first = (state.project.connections || [])[0];
    const base = (slugify(state.project.name) || 'pymorph').replace(/-/g, '_').slice(0, 48) || 'pymorph';
    const taken = new Set(state.project.steps.filter((step) => step.type === 'db_export').map((step) => String((step.config || {}).table || '').toLowerCase()));
    let table = `${base}_export`;
    let counter = 2;
    while (taken.has(table.toLowerCase())) { table = `${base}_export_${counter}`; counter += 1; }
    return { connection: first ? first.id : '', mode: 'replace', schema: '', table, skip_existing: false, key_columns: [] };
  }
  if (type === 'api_export') {
    const firstApi = (state.project.api_connections || [])[0];
    return { connection: firstApi ? firstApi.id : '', method: 'POST', path: '', params: [], body_key: '' };
  }
  return {};
}

function addStep(type, index, options = {}) {
  const steps = state.project.steps;
  const position = Number.isInteger(index) ? Math.max(0, Math.min(index, steps.length)) : steps.length;
  const meta = metaFor(type);
  const config = options.config || defaultConfigFor(type, position);
  const baseName = options.name || (type === 'export'
    ? ({ xlsx: 'Export Excel', json: 'Export JSON', tsv: 'Export TSV', parquet: 'Export Parquet', auto: 'Export file' }[config.format] || 'Export CSV')
    : (STEP_BASE_NAMES[type] || meta.label));
  const step = { id: genStepId(), type, name: uniqueStepName(baseName), config };
  steps.splice(position, 0, step);
  state.selectedId = step.id;
  state.search = '';
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  markDirty();
  renderAll();
  executeRun(false);
  return step;
}

function addSourceStepAt(path, index) {
  const ext = `.${String(path || '').split('.').pop().toLowerCase()}`;
  const config = { path, format: 'auto', delimiter: ',', encoding: '', sheet: '', record_path: '', row_path: '', flatten: false, columns: '', limit: '' };
  if (ext === '.json') { config.format = 'json'; config.flatten = true; }
  else if (ext === '.xml') config.format = 'xml';
  else if (ext === '.parquet') config.format = 'parquet';
  addStep('source', index, { name: `Load ${basename(path) || 'file'}`, config });
}

function openAddStepModal(index = null) {
  if (!state.project) return;
  const steps = state.project.steps;
  if (index == null) {
    const selected = getSelectedStep();
    index = selected ? stepIndex(selected) + 1 : steps.length;
  }
  pendingInsertIndex = Math.max(0, Math.min(Number(index), steps.length));
  const previous = pendingInsertIndex > 0 ? steps[pendingInsertIndex - 1] : null;
  const groupsHtml = ADD_ORDER.map((group) => `<div class="add-group"><div class="add-group-title">${group.group}</div><div class="add-grid">${group.types.map((type) => {
    const meta = TYPE_META[type];
    const title = type === 'source' ? 'Load a file' : meta.addTitle;
    return `<button type="button" class="add-item" data-action="choose-step-type" data-type="${type}"><span class="add-item-ico" style="color:${meta.color};background:${meta.bg}">${icon(meta.icon, 17)}</span><span class="add-item-text"><span class="add-item-name">${esc(title)}</span><span class="add-item-desc">${esc(meta.desc)}</span></span></button>`;
  }).join('')}</div></div>`).join('');
  showModal(`<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Add a step">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('plus', 18)}</span><div><h3>Add a step</h3><p>${previous ? `Insert after “${esc(previous.name)}”` : 'Add the first step in the workflow'}</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close">${icon('x', 18)}</button></div>
    <div class="modal-body"><div class="add-intro">Pick a step to add. You can change its name and settings on the right at any time.</div>${groupsHtml}</div>
  </div></div>`, { type: 'plain' });
}

function handleChooseStepType(type) {
  if (!state.project) return;
  const index = pendingInsertIndex == null ? state.project.steps.length : pendingInsertIndex;
  pendingInsertIndex = null;
  hideModal();
  if (type === 'source') {
    setTimeout(async () => {
      const picked = await openFileBrowser({
        mode: 'file', title: 'Choose a data file', exts: DATA_EXTS,
        startDir: state.projectDir, baseDir: state.path ? state.projectDir : null, allowUpload: true
      });
      if (picked) addSourceStepAt(picked, Math.min(index, state.project.steps.length));
    }, 0);
    return;
  }
  if (type === 'database' || type === 'db_export') {
    const step = addStep(type, index);
    if (!(state.project.connections || []).length) openConnectionEditor('sqlite', null, { forStepId: step.id });
    return;
  }
  if (type === 'api' || type === 'api_export') {
    const step = addStep(type, index);
    if (!(state.project.api_connections || []).length) openApiEditor(null, { forStepId: step.id });
    return;
  }
  addStep(type, index);
}

async function loadDataFileAsNewStep() {
  if (!state.project) return;
  const picked = await openFileBrowser({
    mode: 'file', title: 'Choose a data file', exts: DATA_EXTS,
    startDir: state.projectDir, baseDir: state.path ? state.projectDir : null, allowUpload: true
  });
  if (picked) addSourceStepAt(picked, state.project.steps.length);
}

function moveSelectedStep(delta) {
  const step = getSelectedStep();
  if (!step) return;
  const steps = state.project.steps;
  const from = stepIndex(step);
  const to = from + delta;
  if (to < 0 || to >= steps.length) return;
  state.cellSelection = null;
  steps.splice(to, 0, steps.splice(from, 1)[0]);
  markDirty();
  renderAll();
  executeRun(false);
}

function duplicateSelectedStep() {
  const step = getSelectedStep();
  if (!step) return;
  const steps = state.project.steps;
  const index = stepIndex(step);
  const copy = clone(step);
  copy.id = genStepId();
  copy.name = uniqueStepName(`${step.name || metaFor(step.type).label} copy`);
  steps.splice(index + 1, 0, copy);
  state.selectedId = copy.id;
  state.search = '';
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  markDirty();
  renderAll();
  executeRun(false);
}

async function deleteSelectedStep() {
  const step = getSelectedStep();
  if (!step) return;
  const referencing = state.project.steps.filter((item) => item.id !== step.id && ((item.type === 'join' && (item.config || {}).right_step === step.id) || (item.type === 'union' && (item.config || {}).other_step === step.id)));
  if (referencing.length) {
    const extra = referencing.length > 1 ? ` and ${referencing.length - 1} other ${referencing.length - 1 === 1 ? 'step' : 'steps'}` : '';
    const ok = await confirmDialog({
      title: 'Delete this step?',
      message: `“${referencing[0].name}”${extra} uses “${step.name}”. If you delete it, ${referencing.length === 1 ? 'that step' : 'those steps'} cannot run until you choose another table.`,
      confirmLabel: 'Delete step', danger: true
    });
    if (!ok) return;
  }
  if (!getSelectedStep() || getSelectedStep().id !== step.id) return;
  const steps = state.project.steps;
  const index = stepIndex(step);
  steps.splice(index, 1);
  state.selectedId = steps.length ? steps[Math.min(index, steps.length - 1)].id : null;
  state.search = '';
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  markDirty();
  renderAll();
  executeRun(false);
}

/* ---------------------------------------------------------------- Project actions */

async function discardIfDirty() {
  if (!state.dirty) return true;
  return confirmDialog({
    title: 'Discard unsaved changes?',
    message: 'This project has changes that are not saved. If you continue, those changes are lost.',
    confirmLabel: 'Discard changes', danger: true
  });
}

async function saveProjectTo(path) {
  try {
    const data = await postJson('/api/project/save', { project: state.project, path });
    state.project = data.project;
    state.path = data.path || path;
    state.projectDir = data.project_dir || state.projectDir;
    state.paths = Object.assign({}, state.paths, { project_dir: state.projectDir });
    state.savedSnapshot = JSON.stringify(state.project);
    state.dirty = false;
    state.undoBase = state.savedSnapshot;
    state.lastEditAt = 0;
    clearDraft();
    const nameInput = $('#projectNameInput');
    if (nameInput && document.activeElement !== nameInput) nameInput.value = state.project.name || '';
    renderAll();
    toast(`Project saved to ${data.path}`, 'success', 4200);
  } catch (error) {
    toast(`Could not save the project: ${error.message}`, 'error', 5500);
  }
}

async function saveProjectAs() {
  if (!state.project) return;
  const defaultName = `${slugify(state.project.name) || 'untitled-project'}.pymorph`;
  const startDir = state.path ? state.projectDir : (state.paths.projects || state.paths.root);
  const target = await openFileBrowser({ mode: 'save', title: 'Save project as', exts: PROJECT_EXTS, defaultName, startDir, baseDir: null });
  if (target) await saveProjectTo(target);
}

async function saveProject() {
  if (!state.project) return;
  if (!state.path || state.path === DEMO_PATH) { await saveProjectAs(); return; }
  await saveProjectTo(state.path);
}

async function openProjectByPath(path) {
  try {
    const data = await postJson('/api/project/open', { path });
    adoptState(data, { selectDefault: true });
    toast(`Opened ${data.path}`, 'success', 2600);
  } catch (error) {
    toast(`Could not open the project: ${error.message}`, 'error', 5500);
  }
}

async function openProjectFlow() {
  if (!(await discardIfDirty())) return;
  const startDir = state.paths.projects || state.projectDir || state.paths.root;
  const picked = await openFileBrowser({ mode: 'project', title: 'Open project', exts: PROJECT_EXTS, startDir, baseDir: null });
  if (picked) await openProjectByPath(picked);
}

async function newProjectFlow() {
  if (!(await discardIfDirty())) return;
  try {
    const data = await postJson('/api/project/new', { name: 'Untitled project' });
    adoptState(data, { selectDefault: true });
    toast('New project ready. Load a file to begin.', 'info', 3000);
  } catch (error) {
    toast(`Could not start a new project: ${error.message}`, 'error', 5200);
  }
}

/* ---------------------------------------------------------------- Modals */

function modalFocusable() {
  const root = document.querySelector('#modalRoot .modal');
  if (!root) return [];
  return $$('a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])', root)
    .filter((el) => el.getClientRects().length > 0);
}

function focusModal() {
  const root = document.querySelector('#modalRoot .modal');
  if (!root) return;
  const els = modalFocusable();
  const preferred = root.querySelector('[autofocus]')
    || els.find((el) => el.matches('input:not([type="checkbox"]):not([type="radio"]), textarea, select'))
    || els.find((el) => !el.matches('.modal-head .icon-btn'))
    || els[0];
  if (preferred && typeof preferred.focus === 'function') {
    try { preferred.focus({ preventScroll: true }); } catch (error) { try { preferred.focus(); } catch (err) { /* ignore */ } }
  }
}

function showModal(html, meta = {}) {
  const root = $('#modalRoot');
  const wasOpen = !!(root && root.innerHTML.trim());
  if (!wasOpen) lastModalFocus = document.activeElement;
  activeModal = { type: meta.type || 'plain', resolve: meta.resolve || null };
  root.innerHTML = html;
  document.body.classList.add('modal-open');
  enhanceAccessibility(root);
  if (!wasOpen) focusModal();
}

function hideModal() {
  const root = $('#modalRoot');
  activeModal = null;
  if (root) root.innerHTML = '';
  document.body.classList.remove('modal-open');
  const restore = lastModalFocus;
  lastModalFocus = null;
  if (restore && document.contains(restore) && typeof restore.focus === 'function') {
    try { restore.focus({ preventScroll: true }); } catch (error) { /* ignore */ }
  }
}

function cancelModal() {
  const current = activeModal;
  if (!current) return;
  if (current.type === 'browser') fb = null;
  if (current.type === 'connection-form' || current.type === 'connections') connUI = null;
  if (current.type === 'api-connection-form' || current.type === 'api-connections') apiUI = null;
  if (current.type === 'history') historyUI = null;
  if (current.type === 'dashboard') dashboardUI = null;
  if (current.type === 'secrets') secretsUI = null;
  if (current.type === 'sql-editor') sqlUI = null;
  if (current.type === 'catalog') catalogUI = null;
  hideModal();
  if (current.resolve) current.resolve(null);
}

function confirmDialog({ title, message, confirmLabel = 'Continue', danger = false }) {
  return new Promise((resolve) => {
    showModal(`<div class="modal-backdrop"><div class="modal modal-sm" role="dialog" aria-modal="true">
      <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon ${danger ? 'danger' : ''}">${icon(danger ? 'alert' : 'info', 18)}</span><div><h3>${esc(title)}</h3></div></div></div>
      <div class="modal-body"><p class="modal-text">${esc(message)}</p></div>
      <div class="modal-foot"><button type="button" class="btn btn-ghost" id="confirmCancel">Cancel</button><button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" id="confirmOk">${esc(confirmLabel)}</button></div>
    </div></div>`, { type: 'confirm', resolve });
    $('#confirmCancel').addEventListener('click', () => { hideModal(); resolve(false); });
    $('#confirmOk').addEventListener('click', () => { hideModal(); resolve(true); });
    const ok = $('#confirmOk');
    if (ok) ok.focus();
  });
}

/* ---------------------------------------------------------------- Copy/paste steps and drag reorder */

function updateClipboardUI() {
  const btn = $('#sidebarPasteBtn');
  if (!btn) return;
  const available = !!(state.stepClipboard && state.project);
  btn.disabled = !available;
  btn.title = available
    ? `Paste “${state.stepClipboard.name || metaFor(state.stepClipboard.type).label}” after the selected step (Ctrl+V)`
    : 'Copy a step first (Ctrl+C)';
}

function copySelectedStep() {
  const step = getSelectedStep();
  if (!step) return;
  state.stepClipboard = clone(step);
  updateClipboardUI();
  toast(`Copied “${step.name || metaFor(step.type).label}”. Press Ctrl+V or use Paste to add it.`, 'info', 2600);
}

function pasteStep() {
  if (!state.project || !state.stepClipboard) return;
  const steps = state.project.steps;
  const selected = getSelectedStep();
  const index = selected ? stepIndex(selected) + 1 : steps.length;
  const copy = clone(state.stepClipboard);
  copy.id = genStepId();
  copy.name = uniqueStepName(`${copy.name || metaFor(copy.type).label} copy`);
  copy.config = copy.config && typeof copy.config === 'object' ? copy.config : {};
  steps.splice(index, 0, copy);
  state.selectedId = copy.id;
  state.search = '';
  const searchEl = $('#previewSearch');
  if (searchEl) searchEl.value = '';
  markDirty();
  renderAll();
  executeRun(false);
  toast(`Pasted “${copy.name}”.`, 'success', 2400);
}

function reorderStep(dragId, targetId, position) {
  if (!state.project) return false;
  const steps = state.project.steps;
  const from = steps.findIndex((item) => item.id === dragId);
  if (from < 0 || dragId === targetId || !steps.some((item) => item.id === targetId)) return false;
  const before = steps.map((item) => item.id).join('|');
  const [moved] = steps.splice(from, 1);
  let insertAt = steps.findIndex((item) => item.id === targetId);
  if (insertAt < 0) return false;
  if (position === 'after') insertAt += 1;
  steps.splice(insertAt, 0, moved);
  return steps.map((item) => item.id).join('|') !== before;
}

function clearDropMarks() {
  $$('.drop-before, .drop-after, .is-dragging').forEach((el) => el.classList.remove('drop-before', 'drop-after', 'is-dragging'));
}

/* ---------------------------------------------------------------- Run history and schedule */

function formatRunTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function runTriggerLabel(trigger) {
  if (trigger === 'schedule') return 'Schedule';
  if (trigger === 'cli') return 'Command line';
  return 'Run button';
}

function historyEntryHtml(entry) {
  const ok = !!entry.ok;
  const parts = [`<div class="history-item ${ok ? 'ok' : 'error'}">`];
  parts.push(`<div class="history-item-head"><span class="history-dot ${ok ? 'ok' : 'error'}"></span><span class="history-time">${esc(formatRunTime(entry.at))}</span><span class="history-trigger">${esc(runTriggerLabel(entry.trigger))}</span><span class="history-meta">${ok ? 'OK' : 'Failed'} · ${plural(entry.step_count || 0, 'step', 'steps')}${Number(entry.duration_ms) ? ` · ${formatDuration(entry.duration_ms)}` : ''}</span></div>`);
  if (entry.error) parts.push(`<div class="history-line error-text">${esc(entry.error)}</div>`);
  if (Array.isArray(entry.exported) && entry.exported.length) {
    const written = entry.exported.map((item) => {
      const target = item.kind === 'database' ? `table ${item.target || ''}` : item.kind === 'api' ? `API ${item.target || ''}` : (item.path || item.target || '');
      return `${plural(item.rows || 0, 'row', 'rows')} to ${target}`;
    }).join('; ');
    parts.push(`<div class="history-line">Wrote ${esc(written)}</div>`);
  }
  (entry.errors || []).slice(0, 4).forEach((item) => {
    parts.push(`<div class="history-line error-text">${esc(item.name || 'Step')}: ${esc(item.error || 'Step failed.')}</div>`);
  });
  if (entry.alert) {
    if (entry.alert.ok) parts.push('<div class="history-line alert-ok">Alert sent</div>');
    else parts.push(`<div class="history-line error-text">Alert failed: ${esc(entry.alert.error || 'unknown error')}</div>`);
  }
  const paramKeys = Object.keys(entry.params || {});
  if (paramKeys.length) {
    parts.push(`<div class="history-params">${paramKeys.map((key) => `<span class="picked-chip">${esc(key)}=${esc(entry.params[key])}</span>`).join('')}</div>`);
  }
  parts.push('</div>');
  return parts.join('');
}

function scheduleParamsHtml(schedule) {
  const defs = runParamDefinitions();
  if (!defs.length) return '';
  const values = schedule && schedule.params && typeof schedule.params === 'object' ? schedule.params : {};
  return `<div class="schedule-params"><div class="form-section-row" style="margin-top:10px"><span class="form-section-title">Run parameters</span></div>${defs.map((item, i) => {
    const value = Object.prototype.hasOwnProperty.call(values, item.name) ? values[item.name] : (item.default ?? '');
    return `<div class="form-block"><label class="field-label" for="scheduleParam-${i}">${esc(item.name)}</label><input id="scheduleParam-${i}" class="text-input schedule-param-input" data-schedule-param="${esc(item.name)}" value="${esc(value)}" placeholder="Value for scheduled runs" autocomplete="off" spellcheck="false">${item.description ? `<p class="field-hint">${esc(item.description)}</p>` : ''}</div>`;
  }).join('')}</div>`;
}

function historyModalHtml() {
  const ui = historyUI;
  const projectLabel = state.project ? (state.project.name || 'Untitled project') : 'Project';
  let scheduleBox = `<p class="field-hint">Loading schedule…</p>`;
  if (ui.schedule) {
    const schedule = ui.schedule;
    const mode = schedule.schedule_mode || 'interval';
    const weekdays = Array.isArray(schedule.weekdays) && schedule.weekdays.length ? schedule.weekdays.map(Number) : [0, 1, 2, 3, 4];
    const weekdayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    const alertFormat = schedule.alert_format || 'json';
    const upcoming = Array.isArray(schedule.upcoming) ? schedule.upcoming : [];
    const scheduler = schedule.scheduler && typeof schedule.scheduler === 'object' ? schedule.scheduler : {};
    const headless = !!scheduler.headless;
    const zones = ['UTC', 'Europe/London', 'Europe/Berlin', 'Europe/Paris', 'America/New_York', 'America/Chicago', 'America/Denver', 'America/Los_Angeles', 'Asia/Tokyo', 'Asia/Singapore', 'Australia/Sydney', 'Pacific/Auckland'];
    const webhookHint = alertFormat === 'slack' ? 'PyMorph posts a Slack message to this incoming webhook URL when a scheduled run fails.' : alertFormat === 'teams' ? 'PyMorph posts a Microsoft Teams MessageCard to this webhook URL when a scheduled run fails.' : 'PyMorph sends a JSON POST to this URL when a scheduled run fails.';
    scheduleBox = `<div class="schedule-box">
      <div class="form-section-row"><span class="form-section-title">Schedule while the app is open</span><span class="count-badge">${schedule.enabled ? 'On' : 'Off'}</span></div>
      <div class="schedule-scheduler-state" id="scheduleSchedulerState" data-headless="${headless ? 'true' : 'false'}">
        <strong>Runs without the app: ${headless ? 'on' : 'off'}</strong>
        <span class="field-hint">${headless ? `The headless scheduler is running (PID ${esc(scheduler.pid || '')}). It runs due schedules, so the app does not run them at the same time.` : 'Start <code>pymorph schedule run</code> in a terminal or service to run schedules when the app is closed.'}</span>
      </div>
      <div class="schedule-row">
        <div class="form-block"><label class="check-line"><input type="checkbox" id="histScheduleEnabled" class="chk" ${schedule.enabled ? 'checked' : ''}><span>Run this saved project on a timer</span></label></div>
        <button type="button" class="btn btn-primary" id="histScheduleSave">${icon('save', 15)} Save schedule</button>
      </div>
      <div class="field-row schedule-mode-row">
        <div class="form-block"><label class="field-label" for="scheduleMode">Repeat</label><select id="scheduleMode" class="select"><option value="interval" ${mode === 'interval' ? 'selected' : ''}>Every number of minutes</option><option value="daily" ${mode === 'daily' ? 'selected' : ''}>Every day at a time</option><option value="weekly" ${mode === 'weekly' ? 'selected' : ''}>Selected weekdays at a time</option></select></div>
        <div class="form-block schedule-every" id="scheduleIntervalBlock" ${mode === 'interval' ? '' : 'hidden'}><label class="field-label" for="histScheduleEvery">Every (minutes)</label><input id="histScheduleEvery" class="text-input" type="number" min="1" max="10080" step="1" value="${esc(schedule.every_minutes || 60)}" ${schedule.enabled ? '' : 'disabled'} autocomplete="off"></div>
      </div>
      <div id="scheduleTimeBlock" ${mode === 'interval' ? 'hidden' : ''}>
        <div class="field-row">
          <div class="form-block"><label class="field-label" for="scheduleTimeOfDay">Time of day</label><input id="scheduleTimeOfDay" class="text-input" type="time" value="${esc(schedule.time_of_day || '07:00')}"></div>
          <div class="form-block"><label class="field-label" for="scheduleTimezone">Time zone</label><input id="scheduleTimezone" class="text-input" list="scheduleTimezoneList" value="${esc(schedule.timezone || 'UTC')}" placeholder="UTC" autocomplete="off" spellcheck="false"><datalist id="scheduleTimezoneList">${zones.map((zone) => `<option value="${zone}"></option>`).join('')}</datalist></div>
        </div>
        <div class="form-block" id="scheduleWeekdaysBlock" ${mode === 'weekly' ? '' : 'hidden'}><div class="field-label">Days</div><div class="schedule-weekday-list">${weekdayNames.map((name, index) => `<label class="weekday-check"><input type="checkbox" class="chk schedule-weekday" data-weekday="${index}" ${weekdays.includes(index) ? 'checked' : ''}><span>${name}</span></label>`).join('')}</div></div>
        <p class="field-hint">Times use the selected time zone. PyMorph converts them to UTC for the next run time.</p>
      </div>
      ${scheduleParamsHtml(schedule)}
      <div class="field-row" style="margin-top:10px">
        <div class="form-block"><label class="field-label" for="scheduleMissedPolicy">If scheduled runs were missed</label><select id="scheduleMissedPolicy" class="select"><option value="skip" ${(schedule.missed_policy || 'skip') === 'skip' ? 'selected' : ''}>Skip missed runs</option><option value="run_once" ${schedule.missed_policy === 'run_once' ? 'selected' : ''}>Run once after a missed run</option></select></div>
      </div>
      <div class="form-section-row" style="margin-top:10px"><span class="form-section-title">Alerts</span></div>
      <div class="field-row">
        <div class="form-block"><label class="field-label" for="scheduleAlertFormat">Alert delivery</label><select id="scheduleAlertFormat" class="select"><option value="json" ${alertFormat === 'json' ? 'selected' : ''}>JSON webhook</option><option value="slack" ${alertFormat === 'slack' ? 'selected' : ''}>Slack webhook</option><option value="teams" ${alertFormat === 'teams' ? 'selected' : ''}>Microsoft Teams webhook</option><option value="email" ${alertFormat === 'email' ? 'selected' : ''}>Email</option></select></div>
        <div class="form-block"><label class="field-label" for="scheduleAlertRetries">Retries</label><input id="scheduleAlertRetries" class="text-input" type="number" min="0" max="5" step="1" value="${esc(schedule.alert_retries ?? 2)}" autocomplete="off"></div>
      </div>
      <div id="scheduleWebhookBlock" ${alertFormat === 'email' ? 'hidden' : ''}>${fieldHtml(`Alert webhook on ${alertFormat === 'slack' ? 'failure (Slack)' : alertFormat === 'teams' ? 'failure (Teams)' : 'failure'} (optional)`, `<input id="scheduleWebhook" class="text-input" type="url" value="${esc(schedule.alert_webhook || '')}" placeholder="https://…" autocomplete="off" spellcheck="false">`, webhookHint)}</div>
      <div id="scheduleEmailBlock" ${alertFormat === 'email' ? '' : 'hidden'}>${fieldHtml('Send email alerts to', `<input id="scheduleAlertEmail" class="text-input" type="email" value="${esc(schedule.alert_email || '')}" placeholder="ops@example.com" autocomplete="off" spellcheck="false">`, 'Email alerts use the SMTP settings in <code>PYMORPH_SMTP_HOST</code>, <code>PYMORPH_SMTP_PORT</code>, <code>PYMORPH_SMTP_USER</code>, <code>PYMORPH_SMTP_PASSWORD</code>, <code>PYMORPH_SMTP_FROM</code>, and <code>PYMORPH_SMTP_TLS</code>.')}</div>
      <div class="form-block"><label class="check-line"><input type="checkbox" id="scheduleAlertOnSuccess" class="chk" ${schedule.alert_on_success ? 'checked' : ''}><span>Also send an alert when a scheduled run succeeds</span></label></div>
      <div class="schedule-alert-test">
        <button type="button" class="btn btn-secondary btn-compact" id="scheduleTestAlert">${icon('send', 14)} Send test alert</button>
        <span class="field-hint" id="scheduleAlertTestResult" role="status" aria-live="polite">Sends one test message to the target above. It does not save the schedule.</span>
      </div>
      <div class="schedule-times">
        <strong>Upcoming runs</strong>
        ${upcoming.length ? `<ul class="schedule-upcoming" id="scheduleUpcoming">${upcoming.map((time) => `<li>${esc(formatRunTime(time))}</li>`).join('')}</ul>` : '<p class="field-hint" id="scheduleUpcomingEmpty">Turn the schedule on and save to see the next five run times.</p>'}
        Last scheduled run: ${esc(formatRunTime(schedule.last_run_at))}<br>Next scheduled run: ${esc(formatRunTime(schedule.next_run_at))}<br>Scheduled runs use the saved project on disk and the parameter values above (or their defaults). They write exports, database tables, and API requests. Keep this app open for the timer, or start <code>pymorph schedule run</code> to run schedules without the app. For one project at a run time, use Windows Task Scheduler, a systemd timer, or Docker with <code>pymorph run "path"</code>.
      </div>
    </div>`;
  }
  const entries = ui.entries || [];
  const list = ui.loading
    ? `<p class="field-hint">Loading run history…</p>`
    : entries.length
      ? entries.map(historyEntryHtml).join('')
      : `<p class="field-hint">No runs recorded yet. Press Run, run the project from the command line, or use a schedule.</p>`;
  return `<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Run history and schedule">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('history', 18)}</span><div><h3>Run history &amp; schedule</h3><p>${esc(projectLabel)} · ${esc(state.path || '')}</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${ui.error ? callout(esc(ui.error), 'warn', 'alert') : ''}
      <div class="history-section">${scheduleBox}</div>
      <div class="history-section">
        <div class="form-section-row"><span class="form-section-title">Recent runs</span><span class="count-badge">${formatInt(entries.length)} of ${formatInt(ui.total || 0)}</span><button type="button" class="btn btn-secondary btn-compact" id="histRefresh">${icon('refresh', 14)} Refresh</button></div>
        ${list}
      </div>
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" id="historyClose">Close</button></div>
  </div></div>`;
}

function bindHistoryModal() {
  const enabled = $('#histScheduleEnabled');
  const every = $('#histScheduleEvery');
  if (enabled && every) enabled.addEventListener('change', () => { every.disabled = !enabled.checked; });
  const modeEl = $('#scheduleMode');
  const syncModeFields = () => {
    const mode = modeEl ? modeEl.value : 'interval';
    const intervalBlock = $('#scheduleIntervalBlock');
    const timeBlock = $('#scheduleTimeBlock');
    const weekBlock = $('#scheduleWeekdaysBlock');
    if (intervalBlock) intervalBlock.hidden = mode !== 'interval';
    if (timeBlock) timeBlock.hidden = mode === 'interval';
    if (weekBlock) weekBlock.hidden = mode !== 'weekly';
  };
  if (modeEl) modeEl.addEventListener('change', syncModeFields);
  const formatEl = $('#scheduleAlertFormat');
  const syncAlertFields = () => {
    const format = formatEl ? formatEl.value : 'json';
    const webhookBlock = $('#scheduleWebhookBlock');
    const emailBlock = $('#scheduleEmailBlock');
    if (webhookBlock) webhookBlock.hidden = format === 'email';
    if (emailBlock) emailBlock.hidden = format !== 'email';
  };
  if (formatEl) formatEl.addEventListener('change', syncAlertFields);
  syncModeFields();
  syncAlertFields();
  const testAlert = $('#scheduleTestAlert');
  if (testAlert) testAlert.addEventListener('click', sendTestAlertFromModal);
  const save = $('#histScheduleSave');
  if (save) save.addEventListener('click', saveScheduleFromModal);
  const refresh = $('#histRefresh');
  if (refresh) refresh.addEventListener('click', async () => {
    if (!historyUI) return;
    historyUI.loading = true;
    renderHistoryModal();
    await refreshHistoryModal();
  });
  const close = $('#historyClose');
  if (close) close.addEventListener('click', () => cancelModal());
}

function renderHistoryModal() {
  if (!historyUI) return;
  const root = $('#modalRoot');
  if (root && !root.innerHTML.trim()) lastModalFocus = document.activeElement;
  root.innerHTML = historyModalHtml();
  document.body.classList.add('modal-open');
  activeModal = { type: 'history', resolve: null };
  bindHistoryModal();
  enhanceAccessibility(root);
  if (document.activeElement === lastModalFocus || !document.activeElement || !root.contains(document.activeElement)) focusModal();
}

async function refreshHistoryModal() {
  if (!historyUI || !state.path) return;
  const query = `project_path=${encodeURIComponent(state.path)}&path=${encodeURIComponent(state.path)}`;
  try {
    const [history, schedule] = await Promise.all([api(`/api/history?${query}`), api(`/api/schedule?${query}`)]);
    if (!historyUI) return;
    historyUI.entries = history.entries || [];
    historyUI.total = history.total || 0;
    historyUI.schedule = schedule;
    historyUI.error = '';
  } catch (error) {
    if (historyUI) historyUI.error = error.message || String(error);
  }
  if (!historyUI) return;
  historyUI.loading = false;
  renderHistoryModal();
}

async function openHistoryModal() {
  if (!state.project) return;
  if (!state.path) {
    toast('Save the project first to keep a run history and schedule.', 'info', 4200);
    return;
  }
  historyUI = { entries: [], total: 0, schedule: null, loading: true, error: '' };
  renderHistoryModal();
  await refreshHistoryModal();
}

/* ---------------------------------------------------------------- Run dashboard */

function dashboardScheduleLabel(mode) {
  if (mode === 'daily') return 'Daily';
  if (mode === 'weekly') return 'Weekly';
  return 'Interval';
}

function dashboardRowHtml(item) {
  const last = item.last_run;
  const failed = item.last_status === 'failed';
  const ok = item.last_status === 'ok';
  const statusText = failed ? 'Failed' : ok ? 'OK' : 'Never run';
  const statusClass = failed ? 'error' : ok ? 'ok' : 'never';
  let lastHtml = `<div class="dashboard-last"><span class="dashboard-status ${statusClass}">${statusText}</span></div>`;
  if (last) {
    lastHtml = `<div class="dashboard-last"><span class="history-dot ${ok ? 'ok' : 'error'}"></span><span class="dashboard-status ${statusClass}">${statusText}</span><span class="dashboard-sub">${esc(formatRunTime(last.at))} · ${esc(runTriggerLabel(last.trigger))}</span></div>`;
    if (last.error) lastHtml += `<div class="history-line error-text">${esc(last.error)}</div>`;
    else if (Array.isArray(last.errors) && last.errors.length) {
      const first = last.errors[0] || {};
      lastHtml += `<div class="history-line error-text">${esc(first.name || 'Step')}: ${esc(first.error || 'Step failed.')}</div>`;
    }
  }
  const scheduleHtml = item.schedule_enabled
    ? `<div class="dashboard-next">${item.next_run_at ? esc(formatRunTime(item.next_run_at)) : 'Scheduled'}</div><div class="dashboard-sub">${esc(dashboardScheduleLabel(item.schedule_mode))} schedule on</div>`
    : '<div class="dashboard-sub">Not scheduled</div>';
  return `<div class="dashboard-row ${failed ? 'is-failed' : ''}" data-path="${esc(item.path)}">
    <div class="dashboard-project">
      <div class="dashboard-project-name">${esc(item.name || basename(item.path))}</div>
      <div class="dashboard-project-path" title="${esc(item.path)}">${esc(item.path)}</div>
      <div class="dashboard-sub">${esc(plural(item.total_runs || 0, 'run', 'runs'))} in history</div>
    </div>
    <div class="dashboard-cell" data-cell="last-run"><div class="dashboard-cell-label">Last run</div>${lastHtml}</div>
    <div class="dashboard-cell" data-cell="next-run"><div class="dashboard-cell-label">Next run</div>${scheduleHtml}</div>
    <div class="dashboard-actions"><button type="button" class="btn btn-secondary btn-compact" data-action="dashboard-open" data-path="${esc(item.path)}">${icon('folder', 14)} Open</button></div>
  </div>`;
}

function dashboardModalHtml() {
  const ui = dashboardUI || {};
  const counts = ui.counts || {};
  const scheduler = ui.scheduler || {};
  const projects = Array.isArray(ui.projects) ? ui.projects : [];
  let body = '';
  if (ui.loading) body = '<p class="field-hint">Loading saved projects…</p>';
  else if (ui.error) body = callout(esc(ui.error), 'warn', 'alert');
  else if (!projects.length) body = '<div class="dashboard-empty"><p><strong>No saved projects yet.</strong></p><p class="field-hint">Save a project, run one from the command line, or add a schedule. It then appears here with its last run, status, and next run.</p></div>';
  else body = `<div class="dashboard-list" id="dashboardList">${projects.map(dashboardRowHtml).join('')}</div>`;
  return `<div class="modal-backdrop"><div class="modal modal-lg" role="dialog" aria-modal="true" aria-label="Run dashboard">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('layout', 18)}</span><div><h3>Run dashboard</h3><p>Last run, status, and next run for every saved project</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      <div class="dashboard-summary" id="dashboardSummary">
        <span class="dashboard-stat" data-stat="projects"><strong>${formatInt(counts.projects || 0)}</strong> ${plural(counts.projects || 0, 'project', 'projects')}</span>
        <span class="dashboard-stat ${Number(counts.failed || 0) > 0 ? 'is-failed' : ''}" data-stat="failed"><strong>${formatInt(counts.failed || 0)}</strong> failed last run</span>
        <span class="dashboard-stat" data-stat="scheduled"><strong>${formatInt(counts.scheduled || 0)}</strong> scheduled</span>
        <span class="dashboard-stat ${scheduler.headless ? 'is-live' : ''}" data-stat="scheduler">${esc(scheduler.message || 'Runs without the app: off')}</span>
        <button type="button" class="btn btn-secondary btn-compact" id="dashboardRefresh">${icon('refresh', 14)} Refresh</button>
      </div>
      ${body}
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" id="dashboardClose">Close</button></div>
  </div></div>`;
}

function bindDashboardModal() {
  const refresh = $('#dashboardRefresh');
  if (refresh) refresh.addEventListener('click', async () => {
    if (!dashboardUI) return;
    dashboardUI.loading = true;
    renderDashboardModal();
    await refreshDashboardModal();
  });
  const close = $('#dashboardClose');
  if (close) close.addEventListener('click', () => cancelModal());
}

function renderDashboardModal() {
  if (!dashboardUI) return;
  const root = $('#modalRoot');
  if (root && !root.innerHTML.trim()) lastModalFocus = document.activeElement;
  root.innerHTML = dashboardModalHtml();
  document.body.classList.add('modal-open');
  activeModal = { type: 'dashboard', resolve: null };
  bindDashboardModal();
  enhanceAccessibility(root);
  if (document.activeElement === lastModalFocus || !document.activeElement || !root.contains(document.activeElement)) focusModal();
}

async function refreshDashboardModal() {
  try {
    const data = await api('/api/dashboard');
    if (!dashboardUI) return;
    dashboardUI.projects = Array.isArray(data.projects) ? data.projects : [];
    dashboardUI.counts = data.counts || {};
    dashboardUI.scheduler = data.scheduler || {};
    dashboardUI.error = '';
  } catch (error) {
    if (dashboardUI) dashboardUI.error = error.message || String(error);
  }
  if (!dashboardUI) return;
  dashboardUI.loading = false;
  renderDashboardModal();
}

async function openDashboardModal() {
  dashboardUI = { projects: [], counts: {}, scheduler: {}, loading: true, error: '' };
  renderDashboardModal();
  await refreshDashboardModal();
}

/* ---------------------------------------------------------------- Data catalog and SQL editor */

function projectRequestBase() {
  const payload = { project: state.project, project_dir: state.projectDir || null, project_path: state.path || null };
  if (state.runParams && typeof state.runParams === 'object') payload.params = state.runParams;
  return payload;
}

function sqlQuoteName(name) {
  return '"' + String(name || '').replace(/"/g, '""') + '"';
}

function sampleTableHtml(columns, rows, { rowNumbers = false } = {}) {
  const cols = Array.isArray(columns) ? columns : [];
  const data = Array.isArray(rows) ? rows : [];
  if (!cols.length) return '<p class="field-hint">No columns to show.</p>';
  const pad = rowNumbers ? 1 : 0;
  const head = `<thead><tr>${rowNumbers ? '<th class="row-num">#</th>' : ''}${cols.map((column) => `<th>${esc(column)}</th>`).join('')}</tr></thead>`;
  let body;
  if (!data.length) {
    body = `<tbody><tr><td class="diff-empty" colspan="${cols.length + pad}">No rows to show.</td></tr></tbody>`;
  } else {
    body = `<tbody>${data.map((row, rowIndex) => `<tr>${rowNumbers ? `<td class="row-num">${rowIndex + 1}</td>` : ''}${(Array.isArray(row) ? row : []).map((value) => {
      const cell = cellDisplay(value);
      return `<td class="${cell.numeric ? 'num' : ''}" title="${esc(cell.text)}">${cell.html}</td>`;
    }).join('')}</tr>`).join('')}</tbody>`;
  }
  return `<div class="diff-table-wrap"><table class="diff-table sample-table">${head}${body}</table></div>`;
}

function catalogNamesMap(entries, includeOpenProject = true) {
  const names = {};
  const steps = includeOpenProject && state.project && Array.isArray(state.project.steps) ? state.project.steps : [];
  steps.forEach((step) => { names[step.id] = step.name || metaFor(step.type).label; });
  (entries || []).forEach((entry) => { names[entry.step_id] = entry.name; });
  return names;
}

function catalogStatsHtml(entry) {
  const stats = Array.isArray(entry.column_stats) ? entry.column_stats : [];
  if (stats.length) {
    const rows = stats.map((item) => `<tr><td>${esc(item.name)}</td><td>${esc(item.type || '')}</td><td class="num">${formatInt(item.empty || 0)}</td><td class="num">${formatInt(item.distinct || 0)}</td><td>${esc(item.min == null ? '' : String(item.min))}</td><td>${esc(item.max == null ? '' : String(item.max))}</td></tr>`).join('');
    return `<div class="diff-table-wrap"><table class="diff-table"><thead><tr><th>Column</th><th>Type</th><th class="num">Empty</th><th class="num">Distinct</th><th>Minimum</th><th>Maximum</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  const columns = Array.isArray(entry.columns) ? entry.columns : [];
  if (!columns.length) return '<p class="field-hint">This table has no columns.</p>';
  return `<p class="field-hint">${esc(columns.join(', '))}</p>`;
}

function catalogExportText(entry) {
  const exp = entry.export;
  if (!exp) return '';
  let target = exp.path || '';
  if (exp.kind === 'api') target = exp.target || 'an API';
  else if (exp.kind === 'database') target = `table ${exp.target || ''}`;
  return `${exp.written ? 'Wrote' : 'Writes on Run'} ${esc(target)}`;
}

function catalogDetailHtml(entry, allEntries, options = {}) {
  const projectPath = entry.project_path || '';
  const isCurrentProject = options.isCurrentProject != null ? Boolean(options.isCurrentProject) : !projectPath;
  const names = catalogNamesMap(allEntries, isCurrentProject);
  const canSave = Boolean(state.path) && isCurrentProject;
  const saving = Boolean(catalogUI && catalogUI.saving);
  const namePills = (ids) => {
    const list = Array.isArray(ids) ? ids : [];
    if (!list.length) return '<span class="field-hint">None</span>';
    return list.map((id) => `<span class="catalog-pill">${esc(names[id] || id)}</span>`).join('');
  };
  const rows = Array.isArray(entry.rows) ? entry.rows : [];
  const previewNote = entry.row_count > rows.length
    ? `First ${formatInt(rows.length)} of ${plural(entry.row_count, 'row', 'rows')}`
    : `All ${plural(entry.row_count, 'row', 'rows')}`;
  const exportText = catalogExportText(entry);
  return `<div class="catalog-detail">
    <div class="catalog-detail-head">
      <div class="catalog-detail-title">
        <h4>${esc(entry.name)}</h4>
        <div class="catalog-meta">
          ${entry.project_name ? `<span class="catalog-badge saved">${esc(entry.project_name)}</span>` : ''}
          <span class="catalog-badge">${esc(entry.type_label)}</span>
          <span class="catalog-badge">Step ${entry.index + 1}</span>
          <span class="catalog-badge">${plural(entry.row_count, 'row', 'rows')} · ${plural(entry.col_count, 'column', 'columns')}</span>
          ${entry.disabled ? '<span class="catalog-badge warn">Step is off</span>' : ''}
        </div>
      </div>
      <div class="catalog-detail-actions">
        ${isCurrentProject
          ? `<button type="button" class="btn btn-secondary btn-compact" id="catalogGoStepBtn">${icon('columns', 14)} Open step</button>
        ${canSave
          ? `<button type="button" class="btn btn-primary btn-compact" id="catalogSaveBtn" data-save-step="${esc(entry.step_id)}" ${saving ? 'disabled' : ''}>${icon('save', 14)} ${saving ? 'Saving…' : 'Save to catalog'}</button>`
          : `<button type="button" class="btn btn-primary btn-compact" id="catalogSaveBtn" disabled title="Save the project file before you save a catalog table.">${icon('save', 14)} Save to catalog</button>`}
        ${entry.col_count > 0 ? `<button type="button" class="btn btn-secondary btn-compact" id="catalogQueryBtn" data-query-table="${esc(entry.sql_name)}">${icon('code', 14)} Query in SQL editor</button>` : ''}`
          : `<span class="field-hint catalog-other-hint">Open <code>${esc(projectPath)}</code> to query or save this table.</span>`}
      </div>
    </div>
    ${projectPath ? `<p class="catalog-sqlname catalog-project-ref">Project: <code>${esc(projectPath)}</code></p>` : ''}
    <p class="catalog-sqlname">SQL table name: <code>${esc(entry.sql_name)}</code></p>
    ${Array.isArray(entry.warnings) && entry.warnings.length ? callout(esc(entry.warnings[0]), 'warn', 'info') : ''}
    <div class="catalog-section">
      <div class="catalog-section-head"><span>Preview</span><span class="field-hint">${esc(previewNote)}</span></div>
      ${sampleTableHtml(entry.columns, rows, { rowNumbers: true })}
    </div>
    <div class="catalog-section">
      <div class="catalog-section-head"><span>Columns</span><span class="field-hint">${plural(entry.col_count, 'column', 'columns')}</span></div>
      ${catalogStatsHtml(entry)}
    </div>
    <div class="catalog-section">
      <div class="catalog-section-head"><span>Lineage</span></div>
      <div class="catalog-lineage">
        <div class="catalog-lineage-row"><span class="catalog-lineage-label">Inputs</span><span class="catalog-lineage-items">${namePills(entry.upstream)}</span></div>
        <div class="catalog-lineage-row"><span class="catalog-lineage-label">Used by</span><span class="catalog-lineage-items">${namePills(entry.downstream)}</span></div>
        ${exportText ? `<div class="catalog-lineage-row"><span class="catalog-lineage-label">Output</span><span class="catalog-lineage-items"><span class="catalog-pill output">${exportText}</span></span></div>` : ''}
      </div>
    </div>
  </div>`;
}

function catalogSavedDetailHtml(item) {
  const versions = Array.isArray(item.versions) ? item.versions : [];
  const wanted = catalogUI ? Number(catalogUI.selectedVersion || 0) : 0;
  const selectedVersion = versions.find((version) => Number(version.version) === wanted) || versions[0] || null;
  if (!selectedVersion) return '<div class="catalog-detail"><p class="field-hint">This saved table has no versions.</p></div>';
  const deleting = Boolean(catalogUI && catalogUI.deleting);
  const rows = Array.isArray(selectedVersion.rows) ? selectedVersion.rows : [];
  const columns = Array.isArray(selectedVersion.columns) ? selectedVersion.columns : [];
  const previewNote = selectedVersion.row_count > rows.length
    ? `First ${formatInt(rows.length)} of ${plural(selectedVersion.row_count, 'row', 'rows')}`
    : `All ${plural(selectedVersion.row_count, 'row', 'rows')}`;
  const source = selectedVersion.source && typeof selectedVersion.source === 'object' ? selectedVersion.source : {};
  const sourceHtml = source.kind === 'sql'
    ? `<div class="catalog-lineage-row"><span class="catalog-lineage-label">Query</span><span class="catalog-lineage-items"><code class="catalog-query">${esc(source.query || '')}</code></span></div>`
    : `<div class="catalog-lineage-row"><span class="catalog-lineage-label">Source</span><span class="catalog-lineage-items"><span class="catalog-pill">Step: ${esc(source.label || source.step_id || 'Unknown step')}</span>${source.step_id ? `<span class="catalog-pill">${esc(source.step_id)}</span>` : ''}</span></div>`;
  const versionOptions = versions.map((version) => `<option value="${Number(version.version)}" ${Number(version.version) === Number(selectedVersion.version) ? 'selected' : ''}>Version ${formatInt(version.version)}${Number(version.version) === Number(item.latest_version) ? ' (latest)' : ''} · ${plural(version.row_count, 'row', 'rows')} · ${esc(formatRunTime(version.saved_at))}</option>`).join('');
  return `<div class="catalog-detail">
    <div class="catalog-detail-head">
      <div class="catalog-detail-title">
        <h4>${esc(item.name)}</h4>
        <div class="catalog-meta">
          <span class="catalog-badge saved">Saved table</span>
          <span class="catalog-badge">Version ${formatInt(selectedVersion.version)} of ${formatInt(item.version_count)}</span>
          <span class="catalog-badge">${plural(selectedVersion.row_count, 'row', 'rows')} · ${plural(columns.length, 'column', 'columns')}</span>
          <span class="catalog-badge">${esc(formatRunTime(selectedVersion.saved_at))}</span>
        </div>
      </div>
      <div class="catalog-detail-actions">
        ${Number(item.version_count) > 1 ? `<button type="button" class="btn btn-secondary btn-compact" id="catalogDeleteVersionBtn" data-delete-table="${esc(item.sql_name)}" data-delete-version="${Number(selectedVersion.version)}" ${deleting ? 'disabled' : ''}>${icon('trash', 14)} ${deleting ? 'Removing…' : 'Remove version'}</button>` : ''}
        <button type="button" class="btn btn-danger btn-compact" id="catalogDeleteTableBtn" data-delete-table="${esc(item.sql_name)}" ${deleting ? 'disabled' : ''}>${icon('trash', 14)} ${deleting ? 'Removing…' : 'Remove saved table'}</button>
      </div>
    </div>
    <p class="catalog-sqlname">SQL table name: <code>${esc(item.sql_name)}</code> · Saved copy: <code>${esc(selectedVersion.file || '')}</code></p>
    ${selectedVersion.missing ? callout(esc(selectedVersion.error || 'The saved copy of this version is missing.'), 'warn', 'alert') : ''}
    <div class="catalog-section">
      <div class="catalog-section-head"><span>Versions</span><span class="field-hint">${plural(item.version_count, 'saved copy', 'saved copies')}</span></div>
      <div class="catalog-version-row">
        <label class="field-label" for="catalogSavedVersion">Show</label>
        <select id="catalogSavedVersion" class="select">${versionOptions}</select>
      </div>
    </div>
    <div class="catalog-section">
      <div class="catalog-section-head"><span>Preview</span><span class="field-hint">${esc(previewNote)}</span></div>
      ${sampleTableHtml(columns, rows, { rowNumbers: true })}
    </div>
    <div class="catalog-section">
      <div class="catalog-section-head"><span>Columns</span><span class="field-hint">${plural(columns.length, 'column', 'columns')}</span></div>
      ${catalogStatsHtml(selectedVersion)}
    </div>
    <div class="catalog-section">
      <div class="catalog-section-head"><span>Source</span></div>
      <div class="catalog-lineage">${sourceHtml}</div>
    </div>
  </div>`;
}

function catalogItemHtml(entry, selected) {
  const isSelected = Boolean(selected && entry.step_id === selected.step_id && (entry.project_path || '') === (selected.project_path || ''));
  return `<button type="button" class="catalog-item ${isSelected ? 'is-selected' : ''}" data-catalog-step="${esc(entry.step_id)}" data-catalog-project="${esc(entry.project_path || '')}" aria-pressed="${isSelected ? 'true' : 'false'}">
      <span class="catalog-item-name">${esc(entry.name)}</span>
      <span class="catalog-item-sql">${esc(entry.sql_name)}</span>
      <span class="catalog-item-meta">${plural(entry.row_count, 'row', 'rows')} · ${plural(entry.col_count, 'column', 'columns')}</span>
    </button>`;
}

function catalogProjectScopeHtml(ui, entries, search) {
  const projects = Array.isArray(ui.projects) ? ui.projects : [];
  if (!projects.length) {
    return '<div class="dashboard-empty"><p><strong>No saved projects yet.</strong></p><p class="field-hint">Save a project file in the <code>projects/</code> folder, then click Refresh. The Dashboard lists projects from the same folder.</p></div>';
  }
  const good = projects.filter((item) => item.ok);
  const failed = projects.filter((item) => !item.ok);
  const failedTitle = failed.length === 1 ? '1 project could not load' : `${failed.length} projects could not load`;
  const failedNote = failed.length
    ? callout(`<strong>${failedTitle}.</strong> The other projects still show their tables.${failed.map((item) => `<span class="catalog-error-line"><strong>${esc(item.path)}</strong>: ${esc(item.error || 'Could not load this project.')}</span>`).join('')}`, 'warn', 'alert')
    : '';
  const totalTables = Number(ui.totalTableCount || 0);
  const summaryBits = [`${plural(ui.projectCount || projects.length, 'saved project', 'saved projects')} in projects/`];
  if (search) summaryBits.push(`${formatInt(entries.length)} of ${plural(totalTables, 'table', 'tables')} match “${esc(search)}”`);
  else summaryBits.push(plural(totalTables, 'table', 'tables'));
  if (failed.length) summaryBits.push(`${plural(failed.length, 'project', 'projects')} could not load`);
  const summary = `<div class="catalog-summary">${summaryBits.join(' · ')}</div>`;
  if (!entries.length) {
    let empty = '';
    if (search && good.length) {
      empty = `<div class="dashboard-empty"><p><strong>No tables match “${esc(search)}”.</strong></p><p class="field-hint">Try another table or column name, or clear the search.</p></div>`;
    } else if (good.length) {
      empty = '<div class="dashboard-empty"><p><strong>No live tables yet.</strong></p><p class="field-hint">The saved projects in projects/ have no step tables to show.</p></div>';
    }
    return `${failedNote}${summary}${empty}`;
  }
  const selected = entries.find((entry) => (entry.project_path || '') === (ui.selectedProjectPath || '') && entry.step_id === ui.selectedStepId) || entries[0];
  const groups = good.map((project) => {
    const projectEntries = entries.filter((entry) => (entry.project_path || '') === project.path);
    if (!projectEntries.length) return '';
    return `<div class="catalog-project-group">
      <div class="catalog-project-label" title="${esc(project.path)}"><span class="catalog-project-name">${esc(project.name)}</span><span class="catalog-project-path">${esc(project.path)}</span></div>
      ${projectEntries.map((entry) => catalogItemHtml(entry, selected)).join('')}
    </div>`;
  }).join('');
  const isCurrent = Boolean(state.path) && (selected.project_path || '') === state.path;
  return `${failedNote}${summary}<div class="catalog-layout">
      <aside class="catalog-side" aria-label="Catalog tables">
        <div class="catalog-list">
          <div class="data-pane-label">PROJECTS <span class="count-badge">${formatInt(ui.projectCount || projects.length)}</span></div>
          ${groups || '<p class="field-hint catalog-saved-empty">No tables to show.</p>'}
        </div>
      </aside>
      <section class="catalog-main" aria-label="Table details">${catalogDetailHtml(selected, entries, { isCurrentProject: isCurrent })}</section>
    </div>`;
}

function catalogModalHtml() {
  const ui = catalogUI || {};
  const scope = ui.scope === 'projects' ? 'projects' : 'project';
  const search = String(ui.search || '');
  const entries = Array.isArray(ui.entries) ? ui.entries : [];
  const saved = Array.isArray(ui.saved) ? ui.saved : [];
  const errors = Array.isArray(ui.errors) ? ui.errors : [];
  const toolbar = `<div class="catalog-toolbar">
      <label class="field-label" for="catalogScope">Scope</label>
      <select id="catalogScope" class="select catalog-scope-select">
        <option value="project" ${scope === 'project' ? 'selected' : ''}>This project</option>
        <option value="projects" ${scope === 'projects' ? 'selected' : ''}>Saved projects (projects/)</option>
      </select>
      <label class="field-label" for="catalogSearch">Search</label>
      <input type="search" id="catalogSearch" class="text-input catalog-search-input" placeholder="Table or column name" autocomplete="off" spellcheck="false" value="${esc(search)}">
      ${search ? '<button type="button" class="btn btn-secondary btn-compact" id="catalogSearchClear">Clear</button>' : ''}
    </div>`;
  let body = '';
  if (ui.loading) {
    body = `<div class="loading-pane"><span class="big-spinner"></span><span>${scope === 'projects' ? 'Reading saved projects…' : 'Reading project tables…'}</span></div>`;
  } else if (ui.error) {
    body = callout(esc(ui.error), 'warn', 'alert');
  } else if (scope === 'projects') {
    body = catalogProjectScopeHtml(ui, entries, search);
  } else if (!entries.length && !saved.length) {
    body = search
      ? `<div class="dashboard-empty"><p><strong>No tables match “${esc(search)}”.</strong></p><p class="field-hint">Try another table or column name, or clear the search. Saved tables match too.</p></div>`
      : `<div class="dashboard-empty"><p><strong>No tables yet.</strong></p><p class="field-hint">Add and run at least one step. Every step output appears here with preview rows, columns, and lineage. You can also save a SQL result from the SQL editor.</p></div>`;
  } else {
    const selectedSaved = saved.find((item) => item.sql_name === ui.selectedSaved) || null;
    const selected = selectedSaved ? null : (entries.find((entry) => entry.step_id === ui.selectedStepId) || entries[entries.length - 1] || null);
    const errorTitle = errors.length === 1 ? '1 step has an error' : `${errors.length} steps have errors`;
    const errorNote = errors.length
      ? callout(`<strong>${errorTitle} and ${errors.length === 1 ? 'is' : 'are'} not in the catalog yet.</strong> Fix ${errors.length === 1 ? 'it' : 'them'} and refresh.${errors.map((item) => `<span class="catalog-error-line"><strong>${esc(item.name || 'Step')}</strong>: ${esc(item.error || 'This step failed.')}</span>`).join('')}`, 'warn', 'alert')
      : '';
    const notice = ui.notice ? callout(ui.notice, 'info', 'check') : '';
    const saveError = ui.saveError ? callout(esc(ui.saveError), 'warn', 'alert') : '';
    const items = entries.map((entry) => catalogItemHtml(entry, selected)).join('');
    const savedItems = saved.map((item) => `<button type="button" class="catalog-item-saved ${selectedSaved && selectedSaved.sql_name === item.sql_name ? 'is-selected' : ''}" data-catalog-saved="${esc(item.sql_name)}" aria-pressed="${selectedSaved && selectedSaved.sql_name === item.sql_name ? 'true' : 'false'}">
      <span class="catalog-item-name">${esc(item.name)}</span>
      <span class="catalog-item-sql">${esc(item.sql_name)}</span>
      <span class="catalog-item-meta">v${formatInt(item.latest_version)} · ${plural(item.row_count, 'row', 'rows')} · ${plural(item.col_count, 'column', 'columns')}</span>
    </button>`).join('');
    const liveList = entries.length ? items : `<p class="field-hint catalog-saved-empty">${search ? 'No live step tables match.' : 'No live step tables.'}</p>`;
    const savedList = saved.length ? savedItems : `<p class="field-hint catalog-saved-empty">${search ? 'No saved tables match.' : 'No saved tables yet. Open a live table and click Save to catalog.'}</p>`;
    const detail = selectedSaved
      ? catalogSavedDetailHtml(selectedSaved)
      : selected
        ? catalogDetailHtml(selected, entries)
        : '<div class="catalog-detail"><p class="field-hint">Pick a table to see its rows and columns.</p></div>';
    body = `${errorNote}${notice}${saveError}<div class="catalog-summary">${plural(entries.length, 'live table', 'live tables')} from ${plural(ui.stepCount || (state.project ? state.project.steps.length : entries.length), 'step', 'steps')} · ${plural(saved.length, 'saved table', 'saved tables')} · ${esc(formatDuration(ui.duration || 0))}</div>
      <div class="catalog-layout">
        <aside class="catalog-side" aria-label="Catalog tables">
          <div class="catalog-list">
            <div class="data-pane-label">LIVE TABLES <span class="count-badge">${formatInt(entries.length)}</span></div>
            ${liveList}
            <div class="data-pane-label catalog-group-label">SAVED TABLES <span class="count-badge">${formatInt(saved.length)}</span></div>
            ${savedList}
          </div>
        </aside>
        <section class="catalog-main" aria-label="Table details">${detail}</section>
      </div>`;
  }
  return `<div class="modal-backdrop"><div class="modal modal-xl catalog-modal" role="dialog" aria-modal="true" aria-label="Data catalog">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('table', 18)}</span><div><h3>Data catalog</h3><p>Live step tables and saved copies. Pick a scope and search table or column names.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">${toolbar}${body}</div>
    <div class="modal-foot"><button type="button" class="btn btn-secondary btn-compact" id="catalogRefresh">${icon('refresh', 14)} Refresh</button><button type="button" class="btn btn-ghost" id="catalogClose">Close</button></div>
  </div></div>`;
}

function bindCatalogModal() {
  const refresh = $('#catalogRefresh');
  if (refresh) refresh.addEventListener('click', async () => {
    if (!catalogUI) return;
    catalogUI.loading = true;
    catalogUI.notice = '';
    catalogUI.saveError = '';
    renderCatalogModal();
    await refreshCatalogModal();
  });
  const scopeSelect = $('#catalogScope');
  if (scopeSelect) scopeSelect.addEventListener('change', async () => {
    if (!catalogUI) return;
    catalogUI.scope = scopeSelect.value === 'projects' ? 'projects' : 'project';
    catalogUI.selectedStepId = '';
    catalogUI.selectedProjectPath = '';
    catalogUI.selectedSaved = '';
    catalogUI.selectedVersion = 0;
    catalogUI.notice = '';
    catalogUI.saveError = '';
    catalogUI.loading = true;
    renderCatalogModal();
    await refreshCatalogModal();
    const again = $('#catalogScope');
    if (again) again.focus();
  });
  const searchInput = $('#catalogSearch');
  if (searchInput) {
    searchInput.addEventListener('input', () => {
      if (!catalogUI) return;
      catalogUI.search = searchInput.value;
      catalogUI.searchCaret = searchInput.selectionStart == null ? searchInput.value.length : searchInput.selectionStart;
      catalogUI.focusTarget = 'search';
      if (catalogUI.searchTimer) clearTimeout(catalogUI.searchTimer);
      catalogUI.searchTimer = setTimeout(() => {
        if (!catalogUI) return;
        catalogUI.searchTimer = null;
        refreshCatalogModal();
      }, 250);
    });
    searchInput.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      if (!catalogUI) return;
      if (catalogUI.searchTimer) { clearTimeout(catalogUI.searchTimer); catalogUI.searchTimer = null; }
      catalogUI.search = searchInput.value;
      catalogUI.searchCaret = searchInput.value.length;
      catalogUI.focusTarget = 'search';
      refreshCatalogModal();
    });
  }
  const clearSearch = $('#catalogSearchClear');
  if (clearSearch) clearSearch.addEventListener('click', () => {
    if (!catalogUI) return;
    if (catalogUI.searchTimer) { clearTimeout(catalogUI.searchTimer); catalogUI.searchTimer = null; }
    catalogUI.search = '';
    catalogUI.searchCaret = 0;
    catalogUI.focusTarget = 'search';
    const inputEl = $('#catalogSearch');
    if (inputEl) inputEl.value = '';
    refreshCatalogModal();
  });
  $$('[data-catalog-step]').forEach((btn) => btn.addEventListener('click', () => {
    if (!catalogUI) return;
    catalogUI.selectedStepId = btn.dataset.catalogStep || '';
    catalogUI.selectedProjectPath = btn.dataset.catalogProject || '';
    catalogUI.selectedSaved = '';
    catalogUI.selectedVersion = 0;
    catalogUI.notice = '';
    catalogUI.saveError = '';
    renderCatalogModal();
    const again = document.querySelector('#modalRoot .catalog-item.is-selected');
    if (again) again.focus();
  }));
  $$('[data-catalog-saved]').forEach((btn) => btn.addEventListener('click', () => {
    if (!catalogUI) return;
    catalogUI.selectedSaved = btn.dataset.catalogSaved || '';
    catalogUI.selectedStepId = '';
    catalogUI.selectedVersion = 0;
    catalogUI.notice = '';
    catalogUI.saveError = '';
    renderCatalogModal();
    const again = document.querySelector('#modalRoot .catalog-item-saved.is-selected');
    if (again) again.focus();
  }));
  const versionSelect = $('#catalogSavedVersion');
  if (versionSelect) versionSelect.addEventListener('change', () => {
    if (!catalogUI) return;
    catalogUI.selectedVersion = Number(versionSelect.value) || 0;
    renderCatalogModal();
    const again = $('#catalogSavedVersion');
    if (again) again.focus();
  });
  const saveBtn = $('#catalogSaveBtn');
  if (saveBtn && !saveBtn.disabled) saveBtn.addEventListener('click', () => {
    saveCatalogStep(saveBtn.dataset.saveStep || '');
  });
  const deleteVersionBtn = $('#catalogDeleteVersionBtn');
  if (deleteVersionBtn && !deleteVersionBtn.disabled) deleteVersionBtn.addEventListener('click', () => {
    removeSavedVersion(deleteVersionBtn.dataset.deleteTable || '', Number(deleteVersionBtn.dataset.deleteVersion) || 0);
  });
  const deleteTableBtn = $('#catalogDeleteTableBtn');
  if (deleteTableBtn && !deleteTableBtn.disabled) deleteTableBtn.addEventListener('click', () => {
    removeSavedTable(deleteTableBtn.dataset.deleteTable || '');
  });
  const queryBtn = $('#catalogQueryBtn');
  if (queryBtn) queryBtn.addEventListener('click', () => {
    const tableName = queryBtn.dataset.queryTable || '';
    cancelModal();
    openSqlEditor(tableName ? `SELECT * FROM ${sqlQuoteName(tableName)} LIMIT 100;` : '');
  });
  const stepBtn = $('#catalogGoStepBtn');
  if (stepBtn) stepBtn.addEventListener('click', () => {
    if (!catalogUI) return;
    const stepId = catalogUI.selectedStepId;
    cancelModal();
    if (stepId) selectStep(stepId);
  });
  const close = $('#catalogClose');
  if (close) close.addEventListener('click', () => cancelModal());
}

async function saveCatalogStep(stepId) {
  if (!catalogUI || catalogUI.saving || !stepId) return;
  catalogUI.saving = true;
  catalogUI.notice = '';
  catalogUI.saveError = '';
  renderCatalogModal();
  try {
    const data = await postJson('/api/catalog/save', { ...projectRequestBase(), source: { kind: 'step', step_id: stepId }, preview_rows: 10 });
    if (!catalogUI) return;
    catalogUI.saving = false;
    catalogUI.saved = Array.isArray(data.saved) ? data.saved : catalogUI.saved;
    const entry = data.entry || {};
    if (entry.sql_name) {
      catalogUI.selectedSaved = entry.sql_name;
      catalogUI.selectedStepId = '';
      catalogUI.selectedVersion = Number(data.version) || 0;
      catalogUI.notice = `${data.created ? 'Saved' : 'Saved a new version of'} <code>${esc(entry.sql_name)}</code> as version ${formatInt(data.version)}.`;
    }
    renderCatalogModal();
    toast(`Saved ${entry.sql_name || 'table'} as version ${formatInt(data.version)}.`, 'success', 3600);
  } catch (error) {
    if (!catalogUI) return;
    catalogUI.saving = false;
    catalogUI.saveError = error.message || String(error);
    renderCatalogModal();
  }
}

async function removeSavedVersion(sqlName, version) {
  if (!catalogUI || catalogUI.deleting || !sqlName || !version) return;
  const item = catalogUI.saved.find((entry) => entry.sql_name === sqlName);
  const name = item ? item.name : sqlName;
  const remaining = Math.max(0, (item ? Number(item.version_count) || 0 : 0) - 1);
  const tail = remaining
    ? ` ${plural(remaining, 'other saved copy stays', 'other saved copies stay')}.`
    : ' This is the last version, so the saved table is removed too.';
  const ok = await confirmDialog({
    title: `Remove version ${formatInt(version)}?`,
    message: `Remove version ${formatInt(version)} of the saved table “${name}” (${sqlName})? Its Parquet copy is deleted from .pymorph_data/catalog.${tail}`,
    confirmLabel: 'Remove version',
    danger: true,
  });
  if (!catalogUI) return;
  if (!ok) { renderCatalogModal(); return; }
  catalogUI.deleting = true;
  catalogUI.notice = '';
  catalogUI.saveError = '';
  renderCatalogModal();
  try {
    const data = await postJson('/api/catalog/delete', { ...projectRequestBase(), sql_name: sqlName, version, preview_rows: 10 });
    if (!catalogUI) return;
    catalogUI.deleting = false;
    catalogUI.saved = Array.isArray(data.saved) ? data.saved : [];
    if (data.entry) {
      catalogUI.selectedSaved = sqlName;
      catalogUI.selectedStepId = '';
      catalogUI.selectedVersion = Number(data.entry.latest_version) || 0;
      catalogUI.notice = `Removed version ${formatInt(version)} of <code>${esc(sqlName)}</code>.`;
    } else {
      catalogUI.selectedSaved = '';
      catalogUI.selectedVersion = 0;
      const last = catalogUI.entries.length ? catalogUI.entries[catalogUI.entries.length - 1] : null;
      catalogUI.selectedStepId = last ? last.step_id : '';
      catalogUI.notice = `Removed version ${formatInt(version)} of <code>${esc(sqlName)}</code>. No versions remain, so the saved table is removed.`;
    }
    renderCatalogModal();
    toast(`Removed version ${formatInt(version)} of ${sqlName}.`, 'success', 3600);
  } catch (error) {
    if (!catalogUI) return;
    catalogUI.deleting = false;
    catalogUI.saveError = error.message || String(error);
    renderCatalogModal();
  }
}

async function removeSavedTable(sqlName) {
  if (!catalogUI || catalogUI.deleting || !sqlName) return;
  const item = catalogUI.saved.find((entry) => entry.sql_name === sqlName);
  const name = item ? item.name : sqlName;
  const copies = Math.max(1, item ? Number(item.version_count) || 1 : 1);
  const ok = await confirmDialog({
    title: 'Remove saved table?',
    message: `Remove the saved table “${name}” (${sqlName}) and ${plural(copies, 'saved copy', 'saved copies')}? The Parquet files are deleted from .pymorph_data/catalog. Live step tables stay.`,
    confirmLabel: 'Remove saved table',
    danger: true,
  });
  if (!catalogUI) return;
  if (!ok) { renderCatalogModal(); return; }
  catalogUI.deleting = true;
  catalogUI.notice = '';
  catalogUI.saveError = '';
  renderCatalogModal();
  try {
    const data = await postJson('/api/catalog/delete', { ...projectRequestBase(), sql_name: sqlName, preview_rows: 10 });
    if (!catalogUI) return;
    catalogUI.deleting = false;
    catalogUI.saved = Array.isArray(data.saved) ? data.saved : [];
    catalogUI.selectedSaved = '';
    catalogUI.selectedVersion = 0;
    const last = catalogUI.entries.length ? catalogUI.entries[catalogUI.entries.length - 1] : null;
    catalogUI.selectedStepId = last ? last.step_id : '';
    catalogUI.notice = `Removed the saved table <code>${esc(sqlName)}</code> and ${plural(copies, 'saved copy', 'saved copies')}.`;
    renderCatalogModal();
    toast(`Removed saved table ${sqlName}.`, 'success', 3600);
  } catch (error) {
    if (!catalogUI) return;
    catalogUI.deleting = false;
    catalogUI.saveError = error.message || String(error);
    renderCatalogModal();
  }
}

function renderCatalogModal() {
  if (!catalogUI) return;
  const root = $('#modalRoot');
  if (root && !root.innerHTML.trim()) lastModalFocus = document.activeElement;
  root.innerHTML = catalogModalHtml();
  document.body.classList.add('modal-open');
  activeModal = { type: 'catalog', resolve: null };
  bindCatalogModal();
  enhanceAccessibility(root);
  if (document.activeElement === lastModalFocus || !document.activeElement || !root.contains(document.activeElement)) focusModal();
  const focusTarget = catalogUI.focusTarget || '';
  catalogUI.focusTarget = '';
  if (focusTarget === 'search') {
    const input = root.querySelector('#catalogSearch');
    if (input) {
      input.focus();
      try {
        const caret = Math.min(Number(catalogUI.searchCaret) || input.value.length, input.value.length);
        input.setSelectionRange(caret, caret);
      } catch (error) { /* ignore */ }
    }
    return;
  }
  const selectedItem = root.querySelector('.catalog-item.is-selected, .catalog-item-saved.is-selected');
  if (selectedItem) {
    const active = document.activeElement;
    const activeIsItem = active && active.classList && (active.classList.contains('catalog-item') || active.classList.contains('catalog-item-saved'));
    if (activeIsItem && active !== selectedItem) selectedItem.focus();
    if (typeof selectedItem.scrollIntoView === 'function') selectedItem.scrollIntoView({ block: 'nearest' });
  }
}

async function refreshCatalogModal() {
  const ui = catalogUI;
  if (!ui) return;
  const scope = ui.scope === 'projects' ? 'projects' : 'project';
  const search = String(ui.search || '');
  try {
    const payload = scope === 'projects'
      ? { scope, search, preview_rows: 10 }
      : { ...projectRequestBase(), scope, search, preview_rows: 10 };
    const data = await postJson('/api/catalog', payload);
    if (!catalogUI || catalogUI !== ui) return;
    if (scope === 'projects') {
      const projects = Array.isArray(data.projects) ? data.projects : [];
      const entries = [];
      projects.forEach((project) => {
        (Array.isArray(project.entries) ? project.entries : []).forEach((entry) => {
          entries.push({ ...entry, project_name: project.name || entry.project_name || '', project_path: project.path || entry.project_path || '' });
        });
      });
      ui.projects = projects;
      ui.entries = entries;
      ui.saved = [];
      ui.errors = [];
      ui.projectCount = Number(data.project_count || projects.length) || 0;
      ui.failedCount = Number(data.failed_count || 0) || 0;
      ui.tableCount = Number(data.table_count || entries.length) || 0;
      ui.totalTableCount = Number(data.total_table_count || entries.length) || 0;
      const selected = entries.find((entry) => (entry.project_path || '') === (ui.selectedProjectPath || '') && entry.step_id === ui.selectedStepId);
      if (!selected) {
        ui.selectedProjectPath = entries.length ? entries[0].project_path || '' : '';
        ui.selectedStepId = entries.length ? entries[0].step_id : '';
      }
      ui.selectedSaved = '';
      ui.selectedVersion = 0;
    } else {
      ui.projects = [];
      ui.entries = Array.isArray(data.entries) ? data.entries : [];
      ui.errors = Array.isArray(data.errors) ? data.errors : [];
      ui.saved = Array.isArray(data.saved) ? data.saved : [];
      ui.duration = data.duration_ms || 0;
      ui.stepCount = data.step_count || 0;
      ui.projectCount = 0;
      ui.failedCount = 0;
      ui.tableCount = ui.entries.length;
      ui.totalTableCount = Number(data.total_table_count ?? ui.entries.length) || ui.entries.length;
      if (ui.selectedSaved && !ui.saved.some((item) => item.sql_name === ui.selectedSaved)) {
        ui.selectedSaved = '';
        ui.selectedVersion = 0;
      }
      if (!ui.selectedSaved && !ui.entries.some((entry) => entry.step_id === ui.selectedStepId)) {
        ui.selectedStepId = ui.entries.length ? ui.entries[ui.entries.length - 1].step_id : '';
      }
      ui.selectedProjectPath = '';
    }
    ui.error = '';
  } catch (error) {
    if (catalogUI === ui) ui.error = error.message || String(error);
  }
  if (!catalogUI || catalogUI !== ui) return;
  ui.loading = false;
  renderCatalogModal();
}

async function openCatalogModal() {
  if (!state.project) return;
  catalogUI = { entries: [], saved: [], errors: [], loading: true, error: '', selectedStepId: '', selectedSaved: '', selectedVersion: 0, duration: 0, stepCount: 0, notice: '', saveError: '', saving: false, deleting: false, scope: 'project', search: '', projects: [], projectCount: 0, failedCount: 0, tableCount: 0, totalTableCount: 0, searchTimer: null, focusTarget: '', searchCaret: 0, selectedProjectPath: '' };
  renderCatalogModal();
  await refreshCatalogModal();
}

const SQL_RECENT_KEY = 'pymorph:sql-recent';
const SQL_RECENT_MAX = 10;

function sqlOneLine(text) {
  const line = String(text || '').replace(/\s+/g, ' ').trim();
  return line.length > 90 ? `${line.slice(0, 90)}…` : line;
}

function sqlRecentLoad() {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(SQL_RECENT_KEY) || '[]');
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item) => typeof item === 'string' && item.trim()).slice(0, SQL_RECENT_MAX);
  } catch (error) {
    return [];
  }
}

function sqlRecentStore(list) {
  try {
    window.localStorage.setItem(SQL_RECENT_KEY, JSON.stringify(list.slice(0, SQL_RECENT_MAX)));
  } catch (error) { /* ignore */ }
}

function rememberSqlQuery(query) {
  const text = String(query || '').trim();
  if (!text) return;
  const list = sqlRecentLoad().filter((item) => item.trim() !== text);
  list.unshift(text);
  sqlRecentStore(list);
  if (sqlUI) sqlUI.recent = list.slice(0, SQL_RECENT_MAX);
}

function loadRecentSql(indexText) {
  if (!sqlUI) return;
  const index = Number(indexText);
  const list = Array.isArray(sqlUI.recent) ? sqlUI.recent : [];
  const text = list[index];
  if (typeof text !== 'string') return;
  sqlUI.sql = text;
  sqlUI.error = '';
  sqlUI.notice = '';
  sqlUI.saveError = '';
  const input = $('#sqlEditorInput');
  if (input) {
    input.value = text;
    input.focus();
    try { input.setSelectionRange(text.length, text.length); } catch (error) { /* ignore */ }
  }
}

function sqlUseAsStepInfo() {
  const ui = sqlUI || {};
  const result = ui.result;
  const tables = Array.isArray(ui.tables) ? ui.tables : [];
  if (!result || !Array.isArray(result.columns) || !result.columns.length) {
    return { ok: false, reason: 'Use as SQL step works when the query reads one table.' };
  }
  const used = Array.isArray(result.used_tables) ? result.used_tables : [];
  const stepQuery = String(result.step_query || '');
  if (used.length !== 1 || !stepQuery.trim()) {
    const reason = used.length > 1
      ? `Use as SQL step works when the query reads one table. This query reads ${plural(used.length, 'table', 'tables')}.`
      : 'Use as SQL step works when the query reads one table.';
    return { ok: false, reason };
  }
  const table = tables.find((item) => item.name === used[0]);
  const step = table && state.project ? state.project.steps.find((item) => item.id === table.step_id) : null;
  if (!step) return { ok: false, reason: 'Use as SQL step needs a table from a step in this project.' };
  return { ok: true, table: used[0], stepId: step.id, stepName: step.name, query: stepQuery };
}

function useSqlResultAsStep() {
  if (!sqlUI || !sqlUI.result) return;
  const info = sqlUseAsStepInfo();
  if (!info.ok || !state.project) return;
  const step = state.project.steps.find((item) => item.id === info.stepId);
  if (!step) return;
  cancelModal();
  const added = addStep('sql', stepIndex(step) + 1, { config: { query: info.query } });
  toast(`Added the SQL step “${added.name}” after “${step.name}”. Its input is the previous step.`, 'success', 4600);
}

function sqlResultCsv(result) {
  const columns = Array.isArray(result.columns) ? result.columns : [];
  const rows = Array.isArray(result.rows) ? result.rows : [];
  const lines = [columns.map(csvQuote).join(',')];
  rows.forEach((row) => lines.push((Array.isArray(row) ? row : []).map(csvQuote).join(',')));
  return `${lines.join('\r\n')}\r\n`;
}

function copySqlResultCsv() {
  if (!sqlUI || !sqlUI.result) return;
  const result = sqlUI.result;
  const columns = Array.isArray(result.columns) ? result.columns : [];
  if (!columns.length) { toast('No result rows to copy.', 'info', 2400); return; }
  const rows = Array.isArray(result.rows) ? result.rows : [];
  copyTextWithFallback(sqlResultCsv(result)).then((ok) => {
    if (ok) toast(`Copied ${plural(rows.length, 'row', 'rows')} as CSV.`, 'success', 2200);
    else toast('Could not copy the CSV. Check the clipboard permission.', 'error', 3600);
  });
}

const SQL_VIEW_MAX_BARS = 12;

function numericSqlColumns(columns, rows) {
  return (Array.isArray(columns) ? columns : []).filter((name, index) => {
    let seen = 0;
    for (const row of Array.isArray(rows) ? rows : []) {
      const value = Array.isArray(row) ? row[index] : undefined;
      if (value == null || value === '') continue;
      if (typeof value !== 'number' || !Number.isFinite(value)) return false;
      seen += 1;
    }
    return seen > 0;
  });
}

function sqlViewChartData(columns, rows, chart) {
  const cols = Array.isArray(columns) ? columns : [];
  const data = Array.isArray(rows) ? rows : [];
  const spec = chart && typeof chart === 'object' ? chart : {};
  const xName = String(spec.x || '');
  const yName = String(spec.y || '');
  const xIndex = cols.indexOf(xName);
  if (xIndex < 0) return { error: `The chart column '${xName}' is not in the result.` };
  const yIndex = yName ? cols.indexOf(yName) : -1;
  if (yName && yIndex < 0) return { error: `The chart column '${yName}' is not in the result.` };
  const totals = new Map();
  let skipped = 0;
  data.forEach((row) => {
    if (!Array.isArray(row)) return;
    const rawLabel = row[xIndex];
    const label = rawLabel == null || rawLabel === '' ? '(empty)' : String(rawLabel);
    let amount = 1;
    if (yIndex >= 0) {
      const value = row[yIndex];
      if (typeof value !== 'number' || !Number.isFinite(value)) { skipped += 1; return; }
      amount = value;
    }
    totals.set(label, (totals.get(label) || 0) + amount);
  });
  const bars = Array.from(totals.entries())
    .map(([label, value]) => ({ label, value }))
    .sort((a, b) => b.value - a.value || a.label.localeCompare(b.label));
  return { bars, skipped, xName, yName, xLabel: xName, yLabel: yName ? `Total ${yName}` : 'Row count' };
}

function formatChartValue(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '';
  if (Number.isInteger(value)) return formatInt(value);
  return String(Math.round(value * 100) / 100);
}

function sqlViewChartHtml(result, view) {
  const columns = Array.isArray(result.columns) ? result.columns : [];
  const rows = Array.isArray(result.rows) ? result.rows : [];
  const data = sqlViewChartData(columns, rows, view.chart || {});
  if (data.error) return callout(esc(data.error), 'warn', 'alert');
  if (!data.bars.length) return callout('No rows to chart. Run the query again or pick other chart columns.', 'info', 'info');
  const shown = data.bars.slice(0, SQL_VIEW_MAX_BARS);
  const max = Math.max(...shown.map((bar) => bar.value), 0);
  const summary = shown.slice(0, 3).map((bar) => `${bar.label}: ${formatChartValue(bar.value)}`).join(', ');
  const barsHtml = shown.map((bar) => {
    const pct = max > 0 && bar.value > 0 ? Math.max(2, Math.round((bar.value / max) * 100)) : 0;
    return `<div class="view-bar-row">
      <span class="view-bar-label" title="${esc(bar.label)}">${esc(bar.label)}</span>
      <span class="view-bar-track"><span class="view-bar-fill" style="width: ${pct}%"></span></span>
      <span class="view-bar-value">${esc(formatChartValue(bar.value))}</span>
    </div>`;
  }).join('');
  const notes = [`${data.yLabel} by ${data.xLabel}.`];
  if (data.bars.length > shown.length) notes.push(`Showing the top ${formatInt(shown.length)} of ${formatInt(data.bars.length)} groups.`);
  if (data.skipped) notes.push(`${plural(data.skipped, 'row was', 'rows were')} skipped because ${data.yName} is not a number.`);
  return `<div class="view-chart" role="img" aria-label="${esc(`Bar chart: ${data.yLabel} by ${data.xLabel}. ${summary}`)}">
    <div class="view-chart-bars">${barsHtml}</div>
    <p class="field-hint view-chart-note">${esc(notes.join(' '))}</p>
  </div>`;
}

function sqlViewDialog({ columns, rows, initial = {} }) {
  return new Promise((resolve) => {
    const cols = Array.isArray(columns) ? columns : [];
    const numeric = numericSqlColumns(cols, rows);
    const init = initial && typeof initial === 'object' ? initial : {};
    const chart = init.chart && typeof init.chart === 'object' ? init.chart : {};
    const initialKind = init.kind === 'chart' ? 'chart' : 'table';
    const xDefault = cols.includes(chart.x) ? chart.x : (cols[0] || '');
    const yDefault = chart.y && numeric.includes(chart.y) ? chart.y : '';
    const nameDefault = String(init.name || 'query_result');
    showModal(`<div class="modal-backdrop"><div class="modal modal-sm" role="dialog" aria-modal="true" aria-label="Save view">
      <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('save', 18)}</span><div><h3>Save view</h3><p>Keep this query result as a table view or a bar chart. Opening the view runs the query again.</p></div></div><button type="button" class="icon-btn" id="viewDialogClose" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
      <div class="modal-body">
        <div class="view-field">
          <label class="field-label" for="viewName">View name</label>
          <input type="text" id="viewName" class="text-input" maxlength="60" spellcheck="false" autocomplete="off" value="${esc(nameDefault)}" placeholder="View name">
        </div>
        <div class="view-field">
          <label class="field-label" for="viewKind">View type</label>
          <select id="viewKind" class="select">
            <option value="table"${initialKind === 'table' ? ' selected' : ''}>Table</option>
            <option value="chart"${initialKind === 'chart' ? ' selected' : ''}>Bar chart</option>
          </select>
        </div>
        <div class="view-chart-fields" id="viewChartFields">
          <div class="view-field">
            <label class="field-label" for="viewX">Chart labels (X axis)</label>
            <select id="viewX" class="select">${cols.map((name) => `<option value="${esc(name)}"${name === xDefault ? ' selected' : ''}>${esc(name)}</option>`).join('')}</select>
          </div>
          <div class="view-field">
            <label class="field-label" for="viewY">Chart values (Y axis)</label>
            <select id="viewY" class="select"><option value=""${yDefault === '' ? ' selected' : ''}>Count rows</option>${numeric.map((name) => `<option value="${esc(name)}"${name === yDefault ? ' selected' : ''}>Total ${esc(name)}</option>`).join('')}</select>
          </div>
          <p class="field-hint">Count rows shows the number of rows in each group. Pick a number column to show its total for each group.</p>
        </div>
        <p class="field-hint view-dialog-error" id="viewDialogError" style="display: none"></p>
      </div>
      <div class="modal-foot"><button type="button" class="btn btn-ghost" id="viewDialogCancel">Cancel</button><button type="button" class="btn btn-primary" id="viewDialogSave">Save view</button></div>
    </div></div>`, { type: 'view-dialog', resolve });
    const kindEl = $('#viewKind');
    const chartEl = $('#viewChartFields');
    const errorEl = $('#viewDialogError');
    const showChart = () => {
      if (chartEl) chartEl.style.display = kindEl && kindEl.value === 'chart' ? '' : 'none';
    };
    showChart();
    if (kindEl) kindEl.addEventListener('change', showChart);
    const fail = (message) => {
      if (!errorEl) return;
      errorEl.textContent = message;
      errorEl.style.display = 'block';
    };
    const cancel = () => { hideModal(); resolve(null); };
    const close = $('#viewDialogClose');
    if (close) close.addEventListener('click', cancel);
    const cancelBtn = $('#viewDialogCancel');
    if (cancelBtn) cancelBtn.addEventListener('click', cancel);
    const saveBtn = $('#viewDialogSave');
    if (saveBtn) saveBtn.addEventListener('click', () => {
      const nameInput = $('#viewName');
      const name = String(nameInput ? nameInput.value : '').trim();
      if (!name) { fail('Enter a name for the view.'); if (nameInput) nameInput.focus(); return; }
      const kind = kindEl && kindEl.value === 'chart' ? 'chart' : 'table';
      const chartValue = { x: '', y: '' };
      if (kind === 'chart') {
        const xEl = $('#viewX');
        const yEl = $('#viewY');
        const x = xEl ? xEl.value : '';
        if (!x) { fail('Choose a column for the chart X axis.'); if (xEl) xEl.focus(); return; }
        chartValue.x = x;
        chartValue.y = yEl ? yEl.value : '';
      }
      hideModal();
      resolve({ name, kind, chart: chartValue });
    });
    const nameEl = $('#viewName');
    if (nameEl) {
      try { nameEl.setSelectionRange(nameEl.value.length, nameEl.value.length); } catch (error) { /* ignore */ }
      nameEl.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          const btn = $('#viewDialogSave');
          if (btn) btn.click();
        }
      });
    }
  });
}

function openSqlView(sqlName) {
  if (!sqlUI) return;
  const view = (Array.isArray(sqlUI.views) ? sqlUI.views : []).find((item) => item.sql_name === sqlName);
  if (!view) return;
  sqlUI.sql = view.sql;
  sqlUI.activeView = view;
  sqlUI.error = '';
  sqlUI.notice = '';
  sqlUI.saveError = '';
  const input = $('#sqlEditorInput');
  if (input) input.value = view.sql;
  runSqlEditor(true);
}

async function saveSqlView() {
  if (!sqlUI || sqlUI.savingView || !sqlUI.result || !state.path) return;
  const result = sqlUI.result;
  const columns = Array.isArray(result.columns) ? result.columns : [];
  const rows = Array.isArray(result.rows) ? result.rows : [];
  if (!columns.length) return;
  const active = sqlUI.activeView && typeof sqlUI.activeView === 'object' ? sqlUI.activeView : null;
  const initial = active
    ? { name: active.name, kind: active.kind, chart: active.chart || {} }
    : { name: sqlUI.saveName || 'query_result', kind: 'table', chart: { x: columns[0], y: '' } };
  const values = await sqlViewDialog({ columns, rows, initial });
  if (!sqlUI) return;
  if (!values) { renderSqlEditorModal(); return; }
  const query = result.sql || sqlUI.sql || '';
  sqlUI.savingView = true;
  sqlUI.saveError = '';
  sqlUI.notice = '';
  renderSqlEditorModal();
  try {
    const data = await postJson('/api/views/save', { ...projectRequestBase(), name: values.name, sql: query, kind: values.kind, chart: values.chart });
    if (!sqlUI) return;
    sqlUI.savingView = false;
    sqlUI.views = Array.isArray(data.views) ? data.views : [];
    const saved = data.view || {};
    if (sqlUI.activeView && saved.sql_name === sqlUI.activeView.sql_name) sqlUI.activeView = saved;
    const kindLabel = saved.kind === 'chart' ? 'Bar chart' : 'Table';
    sqlUI.notice = `${data.created ? 'Saved' : 'Updated'} the ${kindLabel.toLowerCase()} view <code>${esc(saved.name || values.name)}</code>. Open it from <strong>Views</strong> on the left to run its query again.`;
    renderSqlEditorModal();
    toast(`${data.created ? 'Saved' : 'Updated'} view ${saved.sql_name || values.name}.`, 'success', 3400);
  } catch (error) {
    if (!sqlUI) return;
    sqlUI.savingView = false;
    sqlUI.saveError = error.message || String(error);
    renderSqlEditorModal();
  }
}

async function deleteSqlView() {
  if (!sqlUI || !sqlUI.activeView) return;
  const view = sqlUI.activeView;
  const ok = await confirmDialog({
    title: 'Remove view?',
    message: `Remove the saved view “${view.name}” (${view.sql_name})? The query stays in the SQL editor.`,
    confirmLabel: 'Remove view',
    danger: true,
  });
  if (!sqlUI) return;
  if (!ok) { renderSqlEditorModal(); return; }
  try {
    const data = await postJson('/api/views/delete', { ...projectRequestBase(), sql_name: view.sql_name });
    if (!sqlUI) return;
    sqlUI.views = Array.isArray(data.views) ? data.views : [];
    if (sqlUI.activeView && sqlUI.activeView.sql_name === view.sql_name) sqlUI.activeView = null;
    sqlUI.saveError = '';
    sqlUI.notice = `Removed the view <code>${esc(view.name)}</code>. The query stays in the editor.`;
    renderSqlEditorModal();
    toast(`Removed view ${view.sql_name}.`, 'success', 3200);
  } catch (error) {
    if (!sqlUI) return;
    sqlUI.saveError = error.message || String(error);
    renderSqlEditorModal();
  }
}

function sqlEditorHtml() {
  const ui = sqlUI || {};
  const tables = Array.isArray(ui.tables) ? ui.tables : [];
  const recent = Array.isArray(ui.recent) ? ui.recent : [];
  const views = Array.isArray(ui.views) ? ui.views : [];
  const activeView = ui.activeView && typeof ui.activeView === 'object' ? ui.activeView : null;
  const result = ui.result;
  const tableItems = tables.length
    ? tables.map((table) => `<button type="button" class="sql-table-btn" data-sql-table="${esc(table.name)}" title="Add ${esc(table.name)} to the query">
        <span class="sql-table-name">${esc(table.name)}</span>
        <span class="sql-table-label">${esc(table.label || '')}</span>
        <span class="sql-table-meta">${plural(table.row_count, 'row', 'rows')} · ${plural((table.columns || []).length, 'column', 'columns')}</span>
        <span class="sql-table-cols">${esc((table.columns || []).join(', '))}</span>
      </button>`).join('')
    : `<p class="field-hint">${ui.loading ? 'Reading project tables…' : 'No tables yet. Add a step that loads data first.'}</p>`;
  let resultHtml;
  if (ui.running) {
    resultHtml = '<div class="loading-pane"><span class="big-spinner"></span><span>Running query…</span></div>';
  } else if (ui.error) {
    resultHtml = callout(esc(ui.error), 'warn', 'alert');
  } else if (result) {
    const rows = Array.isArray(result.rows) ? result.rows : [];
    const returned = Number(result.returned ?? rows.length);
    const countText = result.truncated
      ? `Showing the first ${formatInt(returned)} rows (limit ${formatInt(result.max_rows || 500)})`
      : `${plural(returned, 'row', 'rows')} returned`;
    const noticeHtml = ui.notice ? callout(ui.notice, 'info', 'check') : '';
    const saveErrorHtml = ui.saveError ? callout(esc(ui.saveError), 'warn', 'alert') : '';
    let saveRow = '';
    if (Array.isArray(result.columns) && result.columns.length) {
      const saveName = ui.saveName == null ? 'query_result' : ui.saveName;
      const canSaveView = !!state.path;
      const stepInfo = sqlUseAsStepInfo();
      const stepHint = stepInfo.ok
        ? `Adds a SQL step after <strong>${esc(stepInfo.stepName)}</strong>. The table <code>${esc(stepInfo.table)}</code> becomes <code>input</code> (the previous step).`
        : stepInfo.reason;
      saveRow = `<div class="sql-save-row">
        <label class="field-label" for="sqlSaveName">Save result as</label>
        <input type="text" id="sqlSaveName" class="text-input sql-save-name" maxlength="60" spellcheck="false" autocomplete="off" value="${esc(saveName)}" placeholder="Table name">
        <button type="button" class="btn btn-secondary btn-compact" id="sqlSaveBtn" ${ui.saving ? 'disabled' : ''}>${icon('save', 14)} ${ui.saving ? 'Saving…' : 'Save to catalog'}</button>
        <button type="button" class="btn btn-secondary btn-compact" id="sqlCopyCsvBtn">${icon('copy', 14)} Copy CSV</button>
        <button type="button" class="btn btn-secondary btn-compact" id="sqlUseStepBtn" ${stepInfo.ok ? '' : 'disabled'}>${icon('plus', 14)} Use as SQL step</button>
        <button type="button" class="btn btn-secondary btn-compact" id="sqlSaveViewBtn" title="${canSaveView ? 'Save this result as a named table view or bar chart' : 'Save the project file before you save a view.'}" ${ui.savingView || !canSaveView ? 'disabled' : ''}>${icon('table', 14)} ${ui.savingView ? 'Saving view…' : 'Save view'}</button>
      </div>
      <p class="field-hint sql-step-hint" id="sqlUseStepHint">${stepHint}${canSaveView ? '' : ' Save the project file (Ctrl+S) before you save a view.'}</p>`;
    }
    const useChart = !!(activeView && activeView.kind === 'chart');
    const viewHeadHtml = activeView
      ? `<div class="view-head"><div class="catalog-meta"><span class="catalog-badge saved">View: ${esc(activeView.name)}</span><span class="catalog-badge">${useChart ? 'Bar chart' : 'Table'}</span></div><button type="button" class="btn btn-secondary btn-compact" id="sqlDeleteViewBtn">${icon('trash', 14)} Remove view</button></div>`
      : '';
    const bodyHtml = useChart
      ? sqlViewChartHtml(result, activeView)
      : sampleTableHtml(result.columns, rows, { rowNumbers: true });
    resultHtml = `${noticeHtml}${saveErrorHtml}<div class="sql-result-head"><span>${esc(countText)}</span><span>${esc(formatDuration(result.duration_ms || 0))}</span></div>${viewHeadHtml}${saveRow}${bodyHtml}`;
    if (result.truncated) resultHtml += '<p class="field-hint">Add a WHERE clause or a LIMIT to narrow the result. Copy CSV copies the rows shown. Saving to the catalog saves the full query result.</p>';
  } else if (ui.loading) {
    resultHtml = '<div class="loading-pane"><span class="big-spinner"></span><span>Reading project tables…</span></div>';
  } else {
    resultHtml = `<div class="state-pane compact"><span class="state-icon">${icon('code', 22)}</span><h3>Write a query and press Run query</h3><p>Every step output is a table. Click a table on the left to add its name, then run the SELECT.</p></div>`;
  }
  return `<div class="modal-backdrop"><div class="modal modal-xl sql-modal" role="dialog" aria-modal="true" aria-label="SQL editor">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('code', 18)}</span><div><h3>SQL editor</h3><p>Query the tables from this project with DuckDB. SELECT only. Copy the rows as CSV, save a result to the catalog, save a view as a table or bar chart, or use the query as a SQL step.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" aria-label="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      <div class="sql-layout">
        <aside class="sql-side" aria-label="Tables in this project">
          <div class="data-pane-label">TABLES <span class="count-badge">${formatInt(tables.length)}</span></div>
          <p class="field-hint sql-side-hint">Click a table to add its name to the query.</p>
          <div class="sql-tables" id="sqlTables">${tableItems}</div>
          <div class="sql-views" aria-label="Saved views">
            <div class="data-pane-label">VIEWS <span class="count-badge">${formatInt(views.length)}</span></div>
            ${views.length
              ? `<div class="sql-recent-list" id="sqlViewList">${views.map((view) => `<button type="button" class="sql-view-btn${activeView && activeView.sql_name === view.sql_name ? ' is-selected' : ''}" data-sql-view="${esc(view.sql_name)}" title="${esc(view.name)} · ${view.kind === 'chart' ? 'Bar chart' : 'Table'}">
        <span class="sql-view-name">${esc(view.name)}</span>
        <span class="sql-view-kind">${view.kind === 'chart' ? 'Bar chart' : 'Table'}</span>
      </button>`).join('')}</div>`
              : '<p class="field-hint sql-recent-hint" id="sqlViewHint">Save a query result with Save view to keep a table view or bar chart here.</p>'}
          </div>
          <div class="sql-recent" aria-label="Recent queries">
            <div class="data-pane-label">RECENT <span class="count-badge">${formatInt(recent.length)}</span></div>
            ${recent.length
              ? `<div class="sql-recent-list" id="sqlRecentList">${recent.map((item, index) => `<button type="button" class="sql-recent-btn" data-sql-recent="${index}" title="${esc(item)}">${esc(sqlOneLine(item))}</button>`).join('')}</div>`
              : '<p class="field-hint sql-recent-hint" id="sqlRecentHint">Queries you run show here. They stay in this browser.</p>'}
          </div>
        </aside>
        <section class="sql-main" aria-label="SQL query and results">
          <label class="field-label" for="sqlEditorInput">Query</label>
          <textarea id="sqlEditorInput" class="textarea sql-editor-input" rows="6" spellcheck="false" autocomplete="off" autocapitalize="off" placeholder='SELECT * FROM "my_table" LIMIT 100;'>${esc(ui.sql || '')}</textarea>
          <div class="sql-toolbar">
            <button type="button" class="btn btn-primary btn-compact" id="sqlRunBtn">${icon('play', 14)} Run query</button>
            <span class="field-hint">Press Ctrl+Enter to run. One SELECT statement runs at a time. Exports and other writes do not run.</span>
          </div>
          <div class="sql-result" id="sqlResult">${resultHtml}</div>
        </section>
      </div>
    </div>
    <div class="modal-foot"><button type="button" class="btn btn-ghost" id="sqlClose">Close</button></div>
  </div></div>`;
}

function insertSqlTableName(name) {
  const input = $('#sqlEditorInput');
  if (!sqlUI || !name) return;
  if (!input) {
    const text = String(sqlUI.sql || '');
    sqlUI.sql = `${text}${text && !/\s$/.test(text) ? ' ' : ''}${sqlQuoteName(name)}`;
    return;
  }
  const text = input.value;
  const quoted = sqlQuoteName(name);
  const start = input.selectionStart == null ? text.length : input.selectionStart;
  const end = input.selectionEnd == null ? text.length : input.selectionEnd;
  input.value = text.slice(0, start) + quoted + text.slice(end);
  const caret = start + quoted.length;
  sqlUI.sql = input.value;
  input.focus();
  try { input.setSelectionRange(caret, caret); } catch (error) { /* ignore */ }
}

async function runSqlEditor(fromView = false) {
  if (!sqlUI || sqlUI.running) return;
  const input = $('#sqlEditorInput');
  if (input) sqlUI.sql = input.value;
  if (fromView !== true) sqlUI.activeView = null;
  const query = String(sqlUI.sql || '').trim();
  if (!query) {
    sqlUI.error = 'Enter a SQL query first.';
    sqlUI.result = null;
    renderSqlEditorModal();
    return;
  }
  sqlUI.running = true;
  sqlUI.error = '';
  sqlUI.notice = '';
  sqlUI.saveError = '';
  rememberSqlQuery(query);
  renderSqlEditorModal();
  try {
    const data = await postJson('/api/sql', { ...projectRequestBase(), sql: query, max_rows: 500 });
    if (!sqlUI) return;
    sqlUI.result = data;
    if (Array.isArray(data.tables)) sqlUI.tables = data.tables;
    if (Array.isArray(data.views)) sqlUI.views = data.views;
    if (sqlUI.activeView) {
      const current = (sqlUI.views || []).find((item) => item.sql_name === sqlUI.activeView.sql_name);
      sqlUI.activeView = current || null;
    }
    sqlUI.error = '';
  } catch (error) {
    if (!sqlUI) return;
    sqlUI.result = null;
    sqlUI.error = error.message || String(error);
  }
  if (!sqlUI) return;
  sqlUI.running = false;
  sqlUI.loading = false;
  renderSqlEditorModal();
  const again = $('#sqlEditorInput');
  if (again) again.focus();
}

function bindSqlEditorModal() {
  const input = $('#sqlEditorInput');
  if (input) {
    input.addEventListener('input', () => { if (sqlUI) sqlUI.sql = input.value; });
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        runSqlEditor();
      }
    });
  }
  const runBtn = $('#sqlRunBtn');
  if (runBtn) runBtn.addEventListener('click', () => runSqlEditor());
  $$('[data-sql-view]').forEach((btn) => btn.addEventListener('click', () => openSqlView(btn.dataset.sqlView || '')));
  const saveViewBtn = $('#sqlSaveViewBtn');
  if (saveViewBtn && !saveViewBtn.disabled) saveViewBtn.addEventListener('click', saveSqlView);
  const deleteViewBtn = $('#sqlDeleteViewBtn');
  if (deleteViewBtn) deleteViewBtn.addEventListener('click', deleteSqlView);
  const saveNameInput = $('#sqlSaveName');
  if (saveNameInput) saveNameInput.addEventListener('input', () => { if (sqlUI) sqlUI.saveName = saveNameInput.value; });
  const saveBtn = $('#sqlSaveBtn');
  if (saveBtn) saveBtn.addEventListener('click', saveSqlResultToCatalog);
  $$('[data-sql-recent]').forEach((btn) => btn.addEventListener('click', () => loadRecentSql(btn.dataset.sqlRecent || '')));
  const copyBtn = $('#sqlCopyCsvBtn');
  if (copyBtn) copyBtn.addEventListener('click', copySqlResultCsv);
  const useStepBtn = $('#sqlUseStepBtn');
  if (useStepBtn && !useStepBtn.disabled) useStepBtn.addEventListener('click', useSqlResultAsStep);
  $$('[data-sql-table]').forEach((btn) => btn.addEventListener('click', () => insertSqlTableName(btn.dataset.sqlTable || '')));
  const close = $('#sqlClose');
  if (close) close.addEventListener('click', () => cancelModal());
}

async function saveSqlResultToCatalog() {
  if (!sqlUI || sqlUI.saving || !sqlUI.result) return;
  const nameEl = $('#sqlSaveName');
  if (nameEl) sqlUI.saveName = nameEl.value;
  const name = String(sqlUI.saveName || '').trim();
  const query = sqlUI.result.sql || sqlUI.sql || '';
  sqlUI.saving = true;
  sqlUI.saveError = '';
  sqlUI.notice = '';
  renderSqlEditorModal();
  try {
    const data = await postJson('/api/catalog/save', { ...projectRequestBase(), source: { kind: 'sql', sql: query }, name, preview_rows: 10 });
    if (!sqlUI) return;
    sqlUI.saving = false;
    const entry = data.entry || {};
    sqlUI.saveName = name || entry.name || 'SQL result';
    sqlUI.notice = `Saved to the catalog as <code>${esc(entry.sql_name || '')}</code>, version ${formatInt(data.version || 1)}. Open Catalog to see it next to the live tables.`;
    renderSqlEditorModal();
    toast(`Saved ${entry.sql_name || 'result'} as version ${formatInt(data.version || 1)}.`, 'success', 3600);
  } catch (error) {
    if (!sqlUI) return;
    sqlUI.saving = false;
    sqlUI.saveError = error.message || String(error);
    renderSqlEditorModal();
  }
}

function renderSqlEditorModal() {
  if (!sqlUI) return;
  const root = $('#modalRoot');
  if (root && !root.innerHTML.trim()) lastModalFocus = document.activeElement;
  root.innerHTML = sqlEditorHtml();
  document.body.classList.add('modal-open');
  activeModal = { type: 'sql-editor', resolve: null };
  bindSqlEditorModal();
  enhanceAccessibility(root);
  if (document.activeElement === lastModalFocus || !document.activeElement || !root.contains(document.activeElement)) focusModal();
}

async function refreshSqlEditorTables() {
  try {
    const data = await postJson('/api/sql', { ...projectRequestBase(), sql: '' });
    if (!sqlUI) return;
    sqlUI.tables = Array.isArray(data.tables) ? data.tables : [];
    if (Array.isArray(data.views)) sqlUI.views = data.views;
    if (!String(sqlUI.sql || '').trim() && sqlUI.tables.length) {
      const last = sqlUI.tables[sqlUI.tables.length - 1];
      sqlUI.sql = `SELECT * FROM ${sqlQuoteName(last.name)} LIMIT 100;`;
    }
    sqlUI.error = '';
  } catch (error) {
    if (sqlUI) sqlUI.error = error.message || String(error);
  }
  if (!sqlUI) return;
  sqlUI.loading = false;
  renderSqlEditorModal();
}

async function openSqlEditor(prefill = '') {
  if (!state.project) return;
  sqlUI = { tables: [], views: [], activeView: null, sql: typeof prefill === 'string' ? prefill : '', result: null, error: '', loading: true, running: false, saveName: 'query_result', notice: '', saveError: '', saving: false, savingView: false, recent: sqlRecentLoad() };
  renderSqlEditorModal();
  await refreshSqlEditorTables();
}

async function saveScheduleFromModal() {
  if (!historyUI || !state.path) return;
  const enabledEl = $('#histScheduleEnabled');
  const everyEl = $('#histScheduleEvery');
  if (!enabledEl || !everyEl) return;
  const enabled = enabledEl.checked;
  const modeEl = $('#scheduleMode');
  const schedule_mode = modeEl ? modeEl.value : 'interval';
  let every = Number(String(everyEl.value).trim());
  if (schedule_mode === 'interval' && (!Number.isFinite(every) || Math.round(every) !== every || every < 1 || every > 10080)) {
    toast('Enter the interval as a whole number of minutes between 1 and 10080.', 'error', 4600);
    return;
  }
  if (!Number.isFinite(every) || Math.round(every) !== every || every < 1 || every > 10080) every = 60;
  const timeEl = $('#scheduleTimeOfDay');
  const time_of_day = timeEl && timeEl.value ? timeEl.value : '07:00';
  const weekdays = $$('.schedule-weekday').filter((el) => el.checked).map((el) => Number(el.dataset.weekday)).filter((value) => Number.isInteger(value) && value >= 0 && value <= 6);
  if (schedule_mode === 'weekly' && !weekdays.length) {
    toast('Choose at least one weekday for a weekly schedule.', 'error', 4200);
    return;
  }
  const zoneEl = $('#scheduleTimezone');
  const timezone = zoneEl ? (String(zoneEl.value || '').trim() || 'UTC') : 'UTC';
  const params = {};
  $$('.schedule-param-input').forEach((input) => { if (input.dataset.scheduleParam) params[input.dataset.scheduleParam] = input.value; });
  const webhookEl = $('#scheduleWebhook');
  const missedEl = $('#scheduleMissedPolicy');
  const formatEl = $('#scheduleAlertFormat');
  const emailEl = $('#scheduleAlertEmail');
  const retriesEl = $('#scheduleAlertRetries');
  const successEl = $('#scheduleAlertOnSuccess');
  const alert_webhook = webhookEl ? String(webhookEl.value || '').trim() : '';
  const missed_policy = missedEl ? missedEl.value : 'skip';
  const alert_format = formatEl ? formatEl.value : 'json';
  const alert_email = emailEl ? String(emailEl.value || '').trim() : '';
  const alert_on_success = successEl ? successEl.checked : false;
  let alert_retries = retriesEl ? Number(String(retriesEl.value).trim()) : 2;
  if (!Number.isFinite(alert_retries) || Math.round(alert_retries) !== alert_retries || alert_retries < 0 || alert_retries > 5) {
    toast('Enter alert retries as a whole number between 0 and 5.', 'error', 4200);
    return;
  }
  const button = $('#histScheduleSave');
  if (button) button.disabled = true;
  try {
    const entry = await postJson('/api/schedule', {
      project_path: state.path, path: state.path, enabled, every_minutes: every,
      schedule_mode, time_of_day, weekdays, timezone, params, alert_webhook, missed_policy,
      alert_format, alert_email, alert_on_success, alert_retries
    });
    if (historyUI) { historyUI.schedule = entry; historyUI.error = ''; }
    toast(entry.enabled ? `Schedule saved — next run ${formatRunTime(entry.next_run_at)}.` : 'Schedule turned off.', 'success', 4200);
  } catch (error) {
    if (historyUI) historyUI.error = error.message || String(error);
  }
  renderHistoryModal();
}

async function sendTestAlertFromModal() {
  if (!historyUI || !state.path) return;
  const formatEl = $('#scheduleAlertFormat');
  const webhookEl = $('#scheduleWebhook');
  const emailEl = $('#scheduleAlertEmail');
  const retriesEl = $('#scheduleAlertRetries');
  const alert_format = formatEl ? formatEl.value : 'json';
  const alert_webhook = webhookEl ? String(webhookEl.value || '').trim() : '';
  const alert_email = emailEl ? String(emailEl.value || '').trim() : '';
  let alert_retries = retriesEl ? Number(String(retriesEl.value).trim()) : 2;
  const button = $('#scheduleTestAlert');
  const resultEl = $('#scheduleAlertTestResult');
  const showResult = (ok, text) => {
    if (!resultEl) return;
    resultEl.textContent = text;
    resultEl.classList.toggle('alert-ok', ok === true);
    resultEl.classList.toggle('error-text', ok === false);
  };
  if (!Number.isFinite(alert_retries) || Math.round(alert_retries) !== alert_retries || alert_retries < 0 || alert_retries > 5) {
    showResult(false, 'Enter alert retries as a whole number between 0 and 5.');
    return;
  }
  if (alert_format === 'email') {
    if (!alert_email) {
      showResult(false, 'Enter an email address for the alert.');
      if (emailEl) emailEl.focus();
      return;
    }
  } else if (!alert_webhook) {
    showResult(false, 'Enter a webhook URL for the alert.');
    if (webhookEl) webhookEl.focus();
    return;
  }
  if (button) button.disabled = true;
  showResult(null, 'Sending test alert…');
  try {
    const result = await postJson('/api/schedule/test', {
      project_path: state.path, path: state.path, alert_webhook, alert_format, alert_email, alert_retries
    });
    if (!historyUI) return;
    if (result && result.ok) {
      showResult(true, 'Test alert sent.');
      toast('Test alert sent.', 'success', 4200);
    } else {
      const message = `Test alert failed: ${(result && result.error) || 'unknown error'}`;
      showResult(false, message);
      toast(message, 'error', 5200);
    }
  } catch (error) {
    if (!historyUI) return;
    const message = `Test alert failed: ${error.message || error}`;
    showResult(false, message);
    toast(message, 'error', 5200);
  } finally {
    if (button) button.disabled = false;
  }
}

/* ---------------------------------------------------------------- File browser */

function browserStartDir(path, fallback) {
  const raw = String(path || '').replace(/\\/g, '/').trim();
  if (!raw) return fallback || null;
  const full = isAbsolutePath(raw) ? raw : (state.projectDir ? joinPath(state.projectDir, raw) : '');
  if (!full) return fallback || null;
  return dirnamePath(full) || fallback || null;
}

function openFileBrowser(options) {
  return new Promise((resolve) => {
    fb = {
      mode: options.mode || 'file', title: options.title || 'Choose a file', exts: options.exts || [],
      baseDir: options.baseDir || null, allowUpload: !!options.allowUpload, resolve,
      dir: null, parent: null, entries: [], shortcuts: [], truncated: false, selected: null,
      filename: options.defaultName || '', error: '', loading: true,
      recent: (options.mode || 'file') === 'project' ? undefined : []
    };
    showModal(`<div class="modal-backdrop"><div class="modal file-browser" role="dialog" aria-modal="true"><div class="loading-pane" style="flex:1"><span class="big-spinner"></span><span>Opening folder…</span></div></div></div>`, { type: 'browser', resolve });
    loadBrowserDir(options.startDir || '', true);
    if (fb.mode === 'project') loadRecentProjects();
  });
}

async function loadRecentProjects() {
  const browser = fb;
  if (!browser || browser.mode !== 'project') return;
  try {
    const data = await api('/api/recent');
    if (fb !== browser) return;
    browser.recent = Array.isArray(data.projects) ? data.projects : [];
  } catch (error) {
    if (fb !== browser) return;
    browser.recent = [];
  }
  if (fb === browser && activeModal && activeModal.type === 'browser') renderBrowserModal(false);
}

async function loadBrowserDir(dir, initial = false) {
  if (!fb) return;
  const params = new URLSearchParams();
  if (dir) params.set('dir', dir);
  if (fb.baseDir) params.set('base_dir', fb.baseDir);
  if (fb.exts.length) params.set('exts', fb.exts.join(','));
  try {
    const data = await api(`/api/files?${params.toString()}`);
    if (!fb) return;
    fb.dir = data.dir;
    fb.parent = data.parent;
    fb.entries = data.entries || [];
    fb.shortcuts = data.shortcuts || [];
    fb.truncated = !!data.truncated;
    fb.selected = null;
    fb.error = '';
    fb.loading = false;
    renderBrowserModal(initial && fb.mode === 'save');
  } catch (error) {
    if (!fb) return;
    if (initial && dir && !fb._retried) { fb._retried = true; loadBrowserDir('', true); return; }
    fb.loading = false;
    if (!fb.dir) {
      fb.dir = dir || '';
      fb.parent = null;
      fb.entries = [];
      fb.shortcuts = [];
      fb.truncated = false;
    }
    fb.error = error.message || 'Could not open this folder.';
    renderBrowserModal(initial && fb.mode === 'save');
  }
}

function browserEntryHtml(entry) {
  const selected = fb.selected && fb.selected.path === entry.path;
  const meta = entry.is_dir ? 'Folder' : formatBytes(entry.size);
  return `<button type="button" class="fb-row ${entry.is_dir ? 'is-dir' : 'is-file'} ${selected ? 'is-selected' : ''}" data-path="${esc(entry.path)}" title="${esc(entry.name)}">
    <span class="fb-row-ico">${icon(entry.is_dir ? 'folder' : 'fileText', 16)}</span>
    <span class="fb-row-name">${esc(entry.name)}</span>
    <span class="fb-row-meta">${esc(meta)}</span>
  </button>`;
}

function browserHtml() {
  const isSave = fb.mode === 'save';
  const isDir = fb.mode === 'dir';
  const titleIcon = isSave ? 'save' : fb.mode === 'project' ? 'fileText' : 'folder';
  const subtitle = isSave ? 'Choose a folder and enter a file name.' : isDir ? 'Open a folder, then choose it.' : fb.mode === 'project' ? 'Choose a .pymorph project file to open.' : 'Pick a file from this computer.';
  const confirmLabel = isSave ? 'Save here' : isDir ? 'Use this folder' : fb.mode === 'project' ? 'Open project' : 'Choose file';
  const shortcutsHtml = fb.shortcuts.length ? `<div class="fb-shortcuts">${fb.shortcuts.map((item) => `<button type="button" class="fb-shortcut ${item.path === fb.dir ? 'is-current' : ''}" data-action="fb-shortcut" data-path="${esc(item.path)}">${icon(item.label === 'Home' ? 'home' : item.label === 'Examples' ? 'sparkles' : 'folder', 14)}${esc(item.label)}</button>`).join('')}</div>` : '';
  let recentHtml = '';
  if (fb.mode === 'project') {
    if (fb.recent === undefined) {
      recentHtml = `<div class="fb-recent" id="recentProjects"><div class="fb-recent-title">Recent projects</div><div class="field-hint">Loading recent projects…</div></div>`;
    } else if (fb.recent.length) {
      recentHtml = `<div class="fb-recent" id="recentProjects"><div class="fb-recent-title">Recent projects</div>${fb.recent.map((item) => `<button type="button" class="recent-project" data-action="open-recent" data-path="${esc(item.path)}" title="${esc(item.path)}"><span class="recent-project-name">${esc(item.name || basename(item.path))}</span><span class="recent-project-path">${esc(item.path)}</span></button>`).join('')}</div>`;
    }
  }
  const entriesHtml = fb.entries.length
    ? fb.entries.map(browserEntryHtml).join('')
    : `<div class="fb-empty">${icon(fb.error ? 'alert' : 'folder', 22)}<span>${fb.error ? 'Could not read this folder.' : 'This folder has no matching files.'}</span></div>`;
  return `<div class="modal-backdrop"><div class="modal file-browser" role="dialog" aria-modal="true" aria-label="${esc(fb.title)}">
    <div class="modal-head">
      <div class="modal-title-wrap"><span class="modal-icon">${icon(titleIcon, 18)}</span><div><h3>${esc(fb.title)}</h3><p>${subtitle}</p></div></div>
      <button type="button" class="icon-btn" data-action="fb-cancel" title="Close">${icon('x', 18)}</button>
    </div>
    ${shortcutsHtml}
    ${recentHtml}
    <form class="fb-location" id="fbGoForm" autocomplete="off">
      <button type="button" class="icon-btn" data-action="fb-up" title="Up one folder" ${fb.parent ? '' : 'disabled'}>${icon('folderUp', 16)}</button>
      <input id="fbDirInput" class="text-input" value="${esc(fb.dir || '')}" placeholder="Folder path" aria-label="Current folder" spellcheck="false">
      <button type="submit" class="btn btn-secondary btn-compact">Go</button>
    </form>
    <div class="fb-error ${fb.error ? 'show' : ''}" id="fbError">${esc(fb.error || '')}</div>
    <div class="fb-list" id="fbList">${entriesHtml}</div>
    ${fb.truncated ? '<div class="fb-note">Showing the first 800 items in this folder.</div>' : ''}
    <div class="modal-foot fb-foot">
      ${isSave ? `<div class="fb-filename-row"><label for="fbFilename">File name</label><input id="fbFilename" class="text-input" value="${esc(fb.filename)}" placeholder="File name" autocomplete="off" spellcheck="false"></div>` : ''}
      <div class="fb-foot-buttons">
        ${fb.allowUpload ? `<button type="button" class="btn btn-ghost" data-action="fb-upload">${icon('upload', 15)} Upload from computer</button>` : ''}
        <span class="spacer"></span>
        <button type="button" class="btn btn-ghost" data-action="fb-cancel">Cancel</button>
        <button type="button" class="btn btn-primary" id="fbConfirm" ${isSave || isDir ? '' : 'disabled'}>${confirmLabel}</button>
      </div>
    </div>
  </div></div>`;
}

function renderBrowserModal(focusFilename = false) {
  if (!fb || !activeModal || activeModal.type !== 'browser') return;
  $('#modalRoot').innerHTML = browserHtml();
  bindBrowserEvents(focusFilename);
}

function bindBrowserEvents(focusFilename = false) {
  const goForm = $('#fbGoForm');
  if (goForm) {
    goForm.addEventListener('submit', (event) => {
      event.preventDefault();
      const input = $('#fbDirInput');
      const value = (input ? input.value : '').trim();
      if (!value) { setBrowserError('Enter a folder path.'); return; }
      loadBrowserDir(value);
    });
  }
  const list = $('#fbList');
  if (list) {
    list.addEventListener('click', (event) => {
      if (!fb) return;
      const row = event.target.closest('.fb-row');
      if (!row) return;
      const entry = fb.entries.find((item) => item.path === row.dataset.path);
      if (!entry) return;
      if (entry.is_dir) { loadBrowserDir(entry.path); return; }
      fb.selected = entry;
      updateBrowserSelection();
    });
    list.addEventListener('dblclick', (event) => {
      if (!fb) return;
      const row = event.target.closest('.fb-row');
      if (!row) return;
      const entry = fb.entries.find((item) => item.path === row.dataset.path);
      if (entry && !entry.is_dir) { fb.selected = entry; finishBrowserSelection(); }
    });
  }
  const filename = $('#fbFilename');
  if (filename) {
    filename.addEventListener('input', () => { if (!fb) return; fb.filename = filename.value; setBrowserError(''); });
    filename.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); finishBrowserSelection(); } });
    if (focusFilename) {
      filename.focus();
      const dot = filename.value.lastIndexOf('.');
      if (dot > 0) filename.setSelectionRange(0, dot); else filename.select();
    }
  }
  const confirm = $('#fbConfirm');
  if (confirm) confirm.addEventListener('click', finishBrowserSelection);
}

function setBrowserError(message) {
  if (!fb) return;
  fb.error = message || '';
  const el = $('#fbError');
  if (el) { el.textContent = fb.error; el.classList.toggle('show', !!fb.error); }
}

function updateBrowserSelection() {
  if (!fb) return;
  const list = $('#fbList');
  if (list) {
    $$('.fb-row', list).forEach((row) => {
      row.classList.toggle('is-selected', !!(fb.selected && fb.selected.path === row.dataset.path));
    });
  }
  if (fb.mode === 'save' && fb.selected) {
    fb.filename = fb.selected.name;
    const input = $('#fbFilename');
    if (input) input.value = fb.selected.name;
    setBrowserError('');
  }
  const confirm = $('#fbConfirm');
  if (confirm) confirm.disabled = (fb.mode === 'save' || fb.mode === 'dir') ? false : !fb.selected;
}

function browserRelativePath(path, baseDir) {
  if (!baseDir) return path;
  const norm = (value) => String(value || '').replace(/\\/g, '/').replace(/\/+$/, '');
  const full = norm(path);
  const base = norm(baseDir);
  if (full === base) return '.';
  if (full.toLowerCase().startsWith(base.toLowerCase() + '/')) return full.slice(base.length + 1);
  return path;
}

function finishBrowserSelection() {
  if (!fb) return;
  if (fb.mode === 'dir') {
    const folder = fb.dir || '';
    if (!folder) { setBrowserError('Open a folder first.'); return; }
    resolveBrowserWithPath(browserRelativePath(folder, fb.baseDir));
    return;
  }
  if (fb.mode === 'save') {
    const input = $('#fbFilename');
    const raw = String(input ? input.value : fb.filename).trim();
    if (!raw) { setBrowserError('Enter a file name.'); if (input) input.focus(); return; }
    if (raw === '.' || raw === '..') { setBrowserError('Enter a valid file name.'); return; }
    const result = isAbsolutePath(raw) ? raw : joinPath(fb.dir || '', raw);
    resolveBrowserWithPath(result);
    return;
  }
  if (!fb.selected) { setBrowserError('Choose a file first.'); return; }
  resolveBrowserWithPath(fb.selected.rel || fb.selected.path);
}

function resolveBrowserWithPath(path) {
  const current = activeModal;
  fb = null;
  hideModal();
  if (current && current.resolve) current.resolve(path);
}

/* ---------------------------------------------------------------- Database connections */

function databaseKindName(kind) {
  return kind === 'postgres' ? 'PostgreSQL' : kind === 'sqlite' ? 'SQLite' : kind === 'duckdb' ? 'DuckDB' : kind === 'mysql' ? 'MySQL' : kind === 'sqlserver' ? 'SQL Server' : String(kind || 'Database');
}

function dbConnectionDetail(conn) {
  if (!conn) return '';
  if (conn.kind === 'postgres' || conn.kind === 'mysql' || conn.kind === 'sqlserver') {
    const defaultPort = conn.kind === 'mysql' ? 3306 : conn.kind === 'sqlserver' ? 1433 : 5432;
    return `${databaseKindName(conn.kind)} · ${conn.user || 'user'}@${conn.host || 'localhost'}:${conn.port || defaultPort}/${conn.database || 'database'}`;
  }
  if (conn.kind === 'sqlite') return `SQLite · ${conn.path || 'no file chosen'}`;
  if (conn.kind === 'duckdb') return `DuckDB · ${conn.path || 'no file chosen'}`;
  return `${String(conn.kind || 'Unknown')} connection`;
}

function defaultConnectionDraft(kind = 'sqlite') {
  if (kind === 'postgres') return { id: '', name: '', kind: 'postgres', host: 'localhost', port: 5432, database: '', user: '', password: '', ssl_mode: 'prefer' };
  if (kind === 'mysql') return { id: '', name: '', kind: 'mysql', host: 'localhost', port: 3306, database: '', user: '', password: '' };
  if (kind === 'sqlserver') return { id: '', name: '', kind: 'sqlserver', host: 'localhost', port: 1433, database: '', user: '', password: '', schema: 'dbo' };
  if (kind === 'duckdb') return { id: '', name: '', kind: 'duckdb', path: '' };
  return { id: '', name: '', kind: 'sqlite', path: '' };
}

function cleanConnectionDraft(draft) {
  if (draft.kind === 'postgres' || draft.kind === 'mysql' || draft.kind === 'sqlserver') {
    const defaultPort = draft.kind === 'mysql' ? 3306 : draft.kind === 'sqlserver' ? 1433 : 5432;
    const port = Number.parseInt(String(draft.port ?? '').trim(), 10);
    const clean = {
      id: draft.id || '', name: String(draft.name || '').trim(), kind: draft.kind,
      host: String(draft.host || '').trim() || 'localhost', port: Number.isFinite(port) ? port : defaultPort,
      database: String(draft.database || '').trim(), user: String(draft.user || '').trim(),
      password: String(draft.password ?? '')
    };
    if (draft.kind === 'postgres') clean.ssl_mode = draft.ssl_mode || 'prefer';
    if (draft.kind === 'sqlserver') clean.schema = String(draft.schema || 'dbo').trim() || 'dbo';
    return clean;
  }
  if (draft.kind === 'duckdb') return { id: draft.id || '', name: String(draft.name || '').trim(), kind: 'duckdb', path: String(draft.path || '').trim() };
  return { id: draft.id || '', name: String(draft.name || '').trim(), kind: 'sqlite', path: String(draft.path || '').trim() };
}

function genConnId() {
  const used = new Set((state.project.connections || []).map((item) => item.id));
  let id;
  do { id = `conn_${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-3)}`; } while (used.has(id));
  return id;
}

function dbConnectionById(id) {
  const list = state.project && Array.isArray(state.project.connections) ? state.project.connections : [];
  return list.find((item) => item.id === id) || null;
}

function dbTableKey(table) {
  return table.schema ? `${table.schema}.${table.name}` : table.name;
}

function dbTablesKey(conn) {
  if (!conn) return '';
  return JSON.stringify([conn.id, conn.kind, conn.path || '', conn.host || '', conn.port || 0, conn.database || '', conn.user || '', conn.ssl_mode || '', state.projectDir || '']);
}

function invalidateDbTables() {
  state.dbTables = {};
}

async function fetchDbTables(conn, { force = false } = {}) {
  const key = dbTablesKey(conn);
  const existing = state.dbTables[key];
  if (!force && existing && (existing.status === 'loading' || existing.status === 'ready')) return existing;
  const entry = { status: 'loading', tables: [], error: '' };
  state.dbTables[key] = entry;
  try {
    const data = await postJson('/api/db/tables', { connection: conn, project_dir: state.projectDir || null });
    entry.tables = Array.isArray(data.tables) ? data.tables : [];
    entry.status = 'ready';
  } catch (error) {
    entry.error = error.message || 'Could not load tables.';
    entry.status = 'error';
  }
  if (state.dbTables[key] === entry) {
    const step = getSelectedStep();
    if (step && step.type === 'database' && step.config.connection === conn.id && (step.config.mode || 'table') === 'table') renderInspector();
  }
  return entry;
}

function openConnectionsModal() {
  if (!state.project) return;
  connUI = { view: 'list' };
  renderConnectionsModal();
}

function renderConnectionsModal() {
  if (!connUI) return;
  if (connUI.view === 'form') {
    showModal(connectionEditorHtml(), { type: 'connection-form' });
    bindConnectionEditor();
    return;
  }
  showModal(connectionsListHtml(), { type: 'connections' });
}

function connectionsListHtml() {
  const connections = Array.isArray(state.project.connections) ? state.project.connections : [];
  const envExample = '${SALES_DB_PASSWORD}';
  const rows = connections.map((conn) => `<div class="conn-row">
    <span class="conn-ico ${esc(conn.kind)}">${icon('database', 17)}</span>
    <div class="conn-info"><div class="conn-name">${esc(conn.name)}</div><div class="conn-detail" title="${esc(dbConnectionDetail(conn))}">${esc(dbConnectionDetail(conn))}</div></div>
    <div class="conn-actions">
      <button type="button" class="btn btn-secondary btn-sm" data-action="conn-use" data-id="${esc(conn.id)}" title="Add a workflow step that loads from this connection">${icon('plus', 13)} Use</button>
      <button type="button" class="icon-btn" data-action="conn-edit" data-id="${esc(conn.id)}" title="Edit connection">${icon('edit', 16)}</button>
      <button type="button" class="icon-btn danger-hover" data-action="conn-delete" data-id="${esc(conn.id)}" title="Delete connection">${icon('trash', 16)}</button>
    </div>
  </div>`).join('');
  return `<div class="modal-backdrop"><div class="modal connections-modal" role="dialog" aria-modal="true" aria-label="Database connections">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('database', 18)}</span><div><h3>Database connections</h3><p>Saved with this project. Use them in Load from database and Export to database steps.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${connections.length ? `<div class="conn-list">${rows}</div><p class="field-hint" style="margin-top:12px">Passwords are stored in the project file unless you enter an environment variable such as <code>${esc(envExample)}</code>. Set it in your environment or in a <code>.env</code> file in the project folder.</p>` : `<div class="conn-empty"><span class="state-icon">${icon('database', 23)}</span><h3>No connections saved yet</h3><p>Add a SQLite file, a DuckDB file, or a PostgreSQL server. The connection is saved in this project and can be used by any database step.</p></div>`}
    </div>
    <div class="modal-foot conn-foot">
      <button type="button" class="btn btn-secondary" data-action="conn-add" data-kind="sqlite">${icon('plus', 15)} SQLite database</button>
      <button type="button" class="btn btn-secondary" data-action="conn-add" data-kind="duckdb">${icon('plus', 15)} DuckDB file</button>
      <button type="button" class="btn btn-secondary" data-action="conn-add" data-kind="postgres">${icon('plus', 15)} PostgreSQL server</button>
      <button type="button" class="btn btn-secondary" data-action="conn-add" data-kind="mysql">${icon('plus', 15)} MySQL server</button>
      <button type="button" class="btn btn-secondary" data-action="conn-add" data-kind="sqlserver">${icon('plus', 15)} SQL Server</button>
      <span class="spacer"></span>
      <button type="button" class="btn btn-ghost" data-action="modal-close">Close</button>
    </div>
  </div></div>`;
}

function openConnectionEditor(kind = 'sqlite', existingId = null, options = {}) {
  if (!state.project) return;
  let draft;
  let editingId = null;
  if (existingId) {
    const existing = dbConnectionById(existingId);
    if (!existing) return;
    draft = clone(existing);
    kind = existing.kind || 'sqlite';
    editingId = existingId;
  } else {
    draft = defaultConnectionDraft(kind);
  }
  connUI = {
    view: 'form', draft, editingId, forStepId: options.forStepId || null, backToList: !!options.backToList,
    onSaved: typeof options.onSaved === 'function' ? options.onSaved : null,
    error: '', testState: null, testing: false
  };
  renderConnectionsModal();
}

function connectionEditorHtml() {
  const draft = connUI.draft;
  const kind = draft.kind || 'sqlite';
  const kindName = databaseKindName(kind);
  const title = connUI.editingId ? 'Edit connection' : `New ${kindName} connection`;
  const namePlaceholder = kind === 'postgres' || kind === 'mysql' || kind === 'sqlserver' ? 'Sales database' : kind === 'duckdb' ? 'Sales warehouse' : 'Sales data';
  let fields = `<div class="form-block"><label class="field-label" for="connName">Connection name</label><input id="connName" class="text-input" value="${esc(draft.name || '')}" placeholder="${namePlaceholder}" maxlength="80" autocomplete="off" spellcheck="false"></div>`;
  fields += fieldHtml('Database type', selectHtml('connKind', [{ value: 'sqlite', label: 'SQLite file' }, { value: 'duckdb', label: 'DuckDB file' }, { value: 'postgres', label: 'PostgreSQL server' }, { value: 'mysql', label: 'MySQL server' }, { value: 'sqlserver', label: 'SQL Server' }], kind));
  if (kind === 'sqlite' || kind === 'duckdb') {
    const filePlaceholder = kind === 'duckdb' ? 'data/sales.duckdb' : 'data/sales.db';
    fields += fieldHtml('Database file', `<div class="input-group"><input id="connPath" class="text-input" value="${esc(draft.path || '')}" placeholder="${filePlaceholder}" autocomplete="off" spellcheck="false"><button type="button" class="btn btn-secondary btn-compact" data-action="conn-browse">${icon('folder', 15)} Browse</button></div>`, 'A relative path uses the project folder. The file must already exist.');
    fields += kind === 'duckdb'
      ? `<div class="form-tip">${icon('info', 15)}<span>Load steps open DuckDB files read-only. SQL queries can also read Parquet files, for example <code>SELECT * FROM read_parquet('data/orders.parquet')</code>. Export to database steps write only when you press Run.</span></div>`
      : `<div class="form-tip">${icon('info', 15)}<span>Load steps open SQLite files read-only. Export to database steps write to the file only when you press Run.</span></div>`;
  } else {
    const defaultPort = kind === 'mysql' ? 3306 : kind === 'sqlserver' ? 1433 : 5432;
    const userPlaceholder = kind === 'mysql' ? 'root' : kind === 'sqlserver' ? 'sa' : 'postgres';
    fields += `<div class="field-row">${fieldHtml('Host', `<input id="connHost" class="text-input" value="${esc(draft.host ?? 'localhost')}" placeholder="localhost" autocomplete="off" spellcheck="false">`)}${fieldHtml('Port', `<input id="connPort" class="text-input" type="number" min="1" max="65535" value="${esc(draft.port ?? defaultPort)}" autocomplete="off">`)}</div>`;
    fields += fieldHtml('Database', `<input id="connDatabase" class="text-input" value="${esc(draft.database || '')}" placeholder="sales" autocomplete="off" spellcheck="false">`);
    fields += fieldHtml('User', `<input id="connUser" class="text-input" value="${esc(draft.user || '')}" placeholder="${userPlaceholder}" autocomplete="off" spellcheck="false">`);
    const envExample = '${SALES_DB_PASSWORD}';
    fields += fieldHtml('Password', `<input id="connPassword" class="text-input" type="password" value="${esc(draft.password || '')}" placeholder="Password (optional)" autocomplete="new-password" spellcheck="false">`, `Stored in the project file. To keep it out of the file, enter <code>${esc(envExample)}</code> and set it in your environment or in a <code>.env</code> file in the project folder.`);
    if (kind === 'sqlserver') fields += fieldHtml('Schema', `<input id="connSchema" class="text-input" value="${esc(draft.schema || 'dbo')}" placeholder="dbo" autocomplete="off" spellcheck="false">`, 'Default schema for tables. Leave blank to use dbo.');
    if (kind === 'postgres') {
      fields += fieldHtml('SSL mode', selectHtml('connSsl', [
        { value: 'prefer', label: 'Prefer (use SSL when the server supports it)' }, { value: 'disable', label: 'Disable' }, { value: 'require', label: 'Require' },
        { value: 'verify-ca', label: 'Verify certificate authority' }, { value: 'verify-full', label: 'Verify full certificate' }
      ], draft.ssl_mode || 'prefer'));
    }
    if (kind === 'mysql' || kind === 'sqlserver') {
      const pkg = kind === 'mysql' ? 'pymysql' : 'pyodbc';
      fields += `<div class="form-tip">${icon('info', 15)}<span>Needs the optional <code>${pkg}</code> package. Install it with <code>python -m pip install ${pkg}</code> before you test the connection.</span></div>`;
    }
  }
  const testing = !!connUI.testing;
  const errorHtml = connUI.error ? `<div class="fb-error show" style="margin:0 0 10px">${esc(connUI.error)}</div>` : '';
  const test = connUI.testState;
  const testHtml = test ? `<div class="conn-test show ${test.kind}">${icon(test.kind === 'ok' ? 'check' : 'alert', 15)}<span>${esc(test.message)}</span></div>` : '';
  const backButton = connUI.backToList
    ? `<button type="button" class="btn btn-ghost" data-action="conn-back" ${testing ? 'disabled' : ''}>Back</button>`
    : `<button type="button" class="btn btn-ghost" data-action="modal-close" ${testing ? 'disabled' : ''}>Cancel</button>`;
  return `<div class="modal-backdrop"><div class="modal connections-modal" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon">${icon('database', 18)}</span><div><h3>${esc(title)}</h3><p>Saved with this project. Test the connection before you use it in a step.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" ${testing ? 'disabled' : ''}>${icon('x', 18)}</button></div>
    <div class="modal-body"><div class="conn-form">${fields}${errorHtml}${testHtml}</div></div>
    <div class="modal-foot conn-foot">
      <button type="button" class="btn btn-secondary" id="connTestBtn" ${testing ? 'disabled' : ''}>${testing ? '<span class="mini-spinner"></span> Testing…' : `${icon('database', 15)} Test connection`}</button>
      <span class="spacer"></span>
      ${backButton}
      <button type="button" class="btn btn-primary" id="connSaveBtn" ${testing ? 'disabled' : ''}>${connUI.forStepId ? 'Save and use' : 'Save connection'}</button>
    </div>
  </div></div>`;
}

function syncConnectionDraftFromForm() {
  if (!connUI || connUI.view !== 'form') return;
  const draft = connUI.draft;
  const val = (id) => { const el = document.getElementById(id); return el ? el.value : undefined; };
  if (document.getElementById('connName')) draft.name = val('connName');
  if (document.getElementById('connKind')) draft.kind = val('connKind');
  if (draft.kind === 'sqlite' || draft.kind === 'duckdb') {
    if (document.getElementById('connPath')) draft.path = val('connPath');
  } else {
    if (document.getElementById('connHost')) draft.host = val('connHost');
    if (document.getElementById('connPort')) draft.port = val('connPort');
    if (document.getElementById('connDatabase')) draft.database = val('connDatabase');
    if (document.getElementById('connUser')) draft.user = val('connUser');
    if (document.getElementById('connPassword')) draft.password = val('connPassword');
    if (document.getElementById('connSsl')) draft.ssl_mode = val('connSsl');
    if (document.getElementById('connSchema')) draft.schema = val('connSchema');
  }
}

function validateConnectionDraft(draft) {
  if (!String(draft.name || '').trim()) return 'Enter a connection name.';
  if (draft.kind === 'sqlite') return String(draft.path || '').trim() ? '' : 'Choose a SQLite database file.';
  if (draft.kind === 'duckdb') return String(draft.path || '').trim() ? '' : 'Choose a DuckDB database file.';
  if (!['postgres', 'mysql', 'sqlserver'].includes(draft.kind)) return 'Choose SQLite, DuckDB, PostgreSQL, MySQL, or SQL Server.';
  const label = databaseKindName(draft.kind);
  if (!String(draft.host || '').trim()) return `Enter a ${label} host name.`;
  const portText = String(draft.port ?? '').trim();
  if (!/^\d+$/.test(portText) || Number(portText) < 1 || Number(portText) > 65535) return 'Port must be a whole number between 1 and 65535.';
  if (!String(draft.database || '').trim()) return `Enter a ${label} database name.`;
  if (!String(draft.user || '').trim()) return `Enter a ${label} user name.`;
  return '';
}

function bindConnectionEditor() {
  if (!connUI || connUI.view !== 'form') return;
  on('connTestBtn', 'click', testConnectionFromEditor);
  on('connSaveBtn', 'click', saveConnectionFromEditor);
  on('connKind', 'change', (event) => {
    syncConnectionDraftFromForm();
    const previous = clone(connUI.draft);
    const kind = event.target.value;
    const draft = defaultConnectionDraft(kind);
    draft.name = previous.name || '';
    if (kind === 'sqlite' || kind === 'duckdb') {
      draft.path = previous.path || '';
    } else {
      const serverKind = kind;
      draft.host = previous.host || 'localhost';
      draft.port = serverKind === 'mysql' ? 3306 : serverKind === 'sqlserver' ? 1433 : 5432;
      draft.database = previous.database || '';
      draft.user = previous.user || '';
      draft.password = previous.password || '';
      if (serverKind === 'postgres') draft.ssl_mode = previous.ssl_mode || 'prefer';
      if (serverKind === 'sqlserver') draft.schema = previous.schema || 'dbo';
    }
    connUI.draft = draft;
    connUI.error = '';
    connUI.testState = null;
    renderConnectionsModal();
  });
  const nameInput = $('#connName');
  if (nameInput) nameInput.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); saveConnectionFromEditor(); } });
}

async function testConnectionFromEditor() {
  if (!connUI || connUI.view !== 'form' || connUI.testing) return;
  syncConnectionDraftFromForm();
  const error = validateConnectionDraft(connUI.draft);
  if (error) { connUI.error = error; connUI.testState = null; renderConnectionsModal(); return; }
  connUI.error = '';
  connUI.testState = null;
  connUI.testing = true;
  renderConnectionsModal();
  try {
    const result = await postJson('/api/db/test', { connection: cleanConnectionDraft(connUI.draft), project_dir: state.projectDir || null });
    if (!connUI || connUI.view !== 'form') return;
    connUI.testing = false;
    connUI.testState = { kind: 'ok', message: result.message || 'Connection works.' };
    renderConnectionsModal();
  } catch (error) {
    if (!connUI || connUI.view !== 'form') return;
    connUI.testing = false;
    connUI.testState = { kind: 'error', message: error.message || 'Could not connect.' };
    renderConnectionsModal();
  }
}

function saveConnectionFromEditor() {
  if (!connUI || connUI.view !== 'form' || connUI.testing) return;
  syncConnectionDraftFromForm();
  const error = validateConnectionDraft(connUI.draft);
  if (error) { connUI.error = error; connUI.testState = null; renderConnectionsModal(); return; }
  if (!Array.isArray(state.project.connections)) state.project.connections = [];
  const context = connUI;
  const existingIndex = context.editingId ? state.project.connections.findIndex((item) => item.id === context.editingId) : -1;
  const clean = cleanConnectionDraft(context.draft);
  if (existingIndex >= 0) {
    clean.id = state.project.connections[existingIndex].id;
    state.project.connections.splice(existingIndex, 1, clean);
  } else {
    clean.id = genConnId();
    state.project.connections.push(clean);
  }
  connUI = null;
  invalidateDbTables();
  if (context.forStepId) {
    const target = state.project.steps.find((item) => item.id === context.forStepId);
    if (target) {
      target.config = target.config || {};
      target.config.connection = clean.id;
      if (target.type === 'database') {
        target.config.schema = '';
        target.config.table = '';
      }
      if (target.type === 'database' && (!target.name || target.name === 'Load from database' || target.name === 'Database query')) target.name = uniqueStepName(`Load from ${clean.name}`, target.id);
    }
  }
  markDirty();
  if (typeof context.onSaved === 'function') {
    try { context.onSaved(clean); } catch (error) { /* ignore */ }
  }
  if (context.forStepId) {
    hideModal();
    state.selectedId = context.forStepId;
    renderAll();
    executeRun(false);
    const targetStep = state.project.steps.find((item) => item.id === context.forStepId);
    const nextStep = targetStep && targetStep.type === 'db_export' ? 'Enter a table name, then press Run to write.' : 'Pick a table or enter a query.';
    toast(`Saved “${clean.name}”. ${nextStep}`, 'success', 3800);
  } else if (context.backToList) {
    connUI = { view: 'list' };
    renderConnectionsModal();
    renderAll();
    schedulePreview(80);
    toast(`Saved connection “${clean.name}”.`, 'success', 3000);
  } else {
    hideModal();
    renderAll();
    schedulePreview(80);
    toast(`Saved connection “${clean.name}”.`, 'success', 3000);
  }
}

async function browseConnectionFile() {
  if (!connUI || connUI.view !== 'form') return;
  syncConnectionDraftFromForm();
  connUI.error = '';
  const picked = await openFileBrowser({
    mode: 'file', title: connUI.draft.kind === 'duckdb' ? 'Choose a DuckDB database file' : 'Choose a SQLite database file', exts: [],
    startDir: browserStartDir(connUI.draft.path, state.projectDir || state.paths.root || null),
    baseDir: state.path ? state.projectDir : null
  });
  if (!connUI || connUI.view !== 'form') return;
  if (picked) {
    connUI.draft.path = picked;
    connUI.testState = null;
    connUI.error = '';
  }
  renderConnectionsModal();
}

async function deleteConnectionById(id) {
  const conn = dbConnectionById(id);
  if (!conn) return;
  const referencing = state.project.steps.filter((item) => (item.type === 'database' || item.type === 'db_export') && (item.config || {}).connection === id);
  let message = `“${conn.name}” will be removed from this project.`;
  if (referencing.length) {
    message = `“${conn.name}” is used by ${referencing.length === 1 ? `“${referencing[0].name}”` : `${referencing.length} steps`}. If you delete it, ${referencing.length === 1 ? 'that step' : 'those steps'} cannot run until you choose another connection.`;
  }
  const ok = await confirmDialog({ title: 'Delete this connection?', message, confirmLabel: 'Delete connection', danger: true });
  if (!ok) { openConnectionsModal(); return; }
  state.project.connections = (state.project.connections || []).filter((item) => item.id !== id);
  invalidateDbTables();
  markDirty();
  renderAll();
  schedulePreview(80);
  openConnectionsModal();
  toast(`Deleted connection “${conn.name}”.`, 'info', 3000);
}

function addDatabaseStepFromConnection(conn) {
  if (!state.project || !conn) return;
  hideModal();
  addStep('database', state.project.steps.length, {
    name: uniqueStepName(`Load from ${conn.name}`),
    config: { connection: conn.id, mode: 'table', schema: '', table: '', query: '' }
  });
  toast(`Added a database step for “${conn.name}”. Pick a table or switch to Run a SQL query.`, 'info', 4200);
}

/* ---------------------------------------------------------------- API connections */
const API_AUTH_LABEL = { none: 'No authentication', bearer: 'Bearer token', basic: 'Basic auth', header: 'API key header' };
const API_PROVIDER_LABEL = { rest: 'REST API', google_sheets: 'Google Sheets', bigquery: 'Google BigQuery', airtable: 'Airtable' };
const API_PROVIDER_DEFAULT_URL = { google_sheets: 'https://sheets.googleapis.com', bigquery: 'https://bigquery.googleapis.com', airtable: 'https://api.airtable.com' };
const API_GOOGLE_PROVIDERS = ['google_sheets', 'bigquery'];

function apiProvider(conn) {
  const provider = conn && conn.provider ? conn.provider : 'rest';
  return Object.prototype.hasOwnProperty.call(API_PROVIDER_LABEL, provider) ? provider : 'rest';
}

function apiConnectionDetail(conn) {
  if (!conn) return '';
  const provider = apiProvider(conn);
  if (provider === 'airtable') return `${API_PROVIDER_LABEL[provider]} · Personal access token`;
  if (provider !== 'rest') {
    return `${API_PROVIDER_LABEL[provider]} · Google service account${conn.allow_writes ? ' · writes on' : ' · read-only'}`;
  }
  const base = String(conn.base_url || 'no base URL');
  return `${base} · ${API_AUTH_LABEL[conn.auth_type] || 'No authentication'}`;
}

function defaultApiDraft() {
  return { id: '', name: '', provider: 'rest', base_url: '', auth_type: 'none', token: '', username: '', password: '', header_name: '', header_value: '', credentials: '', headers: [], allow_writes: false, shared_id: '', verify_tls: true, timeout_seconds: 30 };
}

function cleanApiDraft(draft) {
  const timeout = Number.parseInt(String(draft.timeout_seconds ?? '').trim(), 10);
  const provider = Object.prototype.hasOwnProperty.call(API_PROVIDER_LABEL, draft.provider) ? draft.provider : 'rest';
  const rest = provider === 'rest';
  const airtable = provider === 'airtable';
  const google = !rest && !airtable;
  const headers = (!rest
    ? []
    : (Array.isArray(draft.headers) ? draft.headers : [])
      .map((item) => ({ name: String((item && item.name) || '').trim(), value: String((item && item.value) || '') }))
      .filter((item) => item.name));
  const auth = google ? 'service_account' : (airtable ? 'bearer' : (Object.prototype.hasOwnProperty.call(API_AUTH_LABEL, draft.auth_type) ? draft.auth_type : 'none'));
  return {
    id: draft.id || '', name: String(draft.name || '').trim(), provider, base_url: String(draft.base_url || '').trim(), auth_type: auth,
    token: (rest || airtable) ? String(draft.token || '') : '', username: rest ? String(draft.username || '').trim() : '', password: rest ? String(draft.password || '') : '',
    header_name: rest ? String(draft.header_name || '').trim() : '', header_value: rest ? String(draft.header_value || '') : '',
    credentials: google ? String(draft.credentials || '') : '', headers,
    allow_writes: google ? draft.allow_writes === true : false,
    shared_id: String(draft.shared_id || '').trim(),
    verify_tls: draft.verify_tls !== false,
    timeout_seconds: Number.isFinite(timeout) && timeout >= 1 && timeout <= 120 ? timeout : 30
  };
}

function genApiId() {
  const used = new Set((state.project.api_connections || []).map((item) => item.id));
  let id;
  do { id = `api_${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-3)}`; } while (used.has(id));
  return id;
}

function apiConnectionById(id) {
  const list = state.project && Array.isArray(state.project.api_connections) ? state.project.api_connections : [];
  return list.find((item) => item.id === id) || null;
}

function defaultApiConfig(connectionId = '') {
  const conn = apiConnectionById(connectionId) || ((state.project.api_connections || [])[0] || null);
  const provider = apiProvider(conn);
  if (provider === 'google_sheets') return { connection: conn.id, spreadsheet_id: '', range: '', value_render: 'unformatted', timeout: '', retries: 0, retry_backoff: 0.5 };
  if (provider === 'bigquery') return { connection: conn.id, project: '', sql: '', dataset: '', location: '', max_rows: 10000, timeout: '', retries: 0, retry_backoff: 0.5 };
  if (provider === 'airtable') return { connection: conn.id, base_id: '', table: '', view: '', max_rows: 1000, timeout: '', retries: 0, retry_backoff: 0.5 };
  return { connection: conn ? conn.id : '', method: 'GET', path: '', params: [], body_type: 'json', body: '', response_format: 'auto', record_path: '', flatten: true, pagination: 'none', page_param: 'page', page_start: 1, page_size_param: 'page_size', page_size: 100, offset_param: 'offset', max_pages: 50 };
}

async function loadSharedApis() {
  try {
    const data = await api('/api/apis/shared');
    sharedApis = Array.isArray(data.connections) ? data.connections : [];
    sharedApiError = '';
  } catch (error) {
    if (!Array.isArray(sharedApis)) sharedApis = [];
    sharedApiError = error.message || 'Could not load shared connections.';
  }
  if (apiUI && apiUI.view === 'list') renderApisModal();
}

function openApisModal() {
  if (!state.project) return;
  apiUI = { view: 'list' };
  renderApisModal();
  loadSharedApis();
}

async function addSharedApiToProject(id) {
  const shared = (Array.isArray(sharedApis) ? sharedApis : []).find((item) => item.id === id);
  if (!shared) return;
  if (!Array.isArray(state.project.api_connections)) state.project.api_connections = [];
  const clean = cleanApiDraft(clone(shared));
  clean.id = genApiId();
  clean.shared_id = shared.id;
  state.project.api_connections.push(clean);
  markDirty();
  renderAll();
  schedulePreview(80);
  openApisModal();
  toast(`Added shared connection “${clean.name}” to this project.`, 'success', 3200);
}

async function deleteSharedApi(id) {
  const shared = (Array.isArray(sharedApis) ? sharedApis : []).find((item) => item.id === id);
  if (!shared) return;
  const ok = await confirmDialog({ title: 'Delete this shared connection?', message: `“${shared.name}” will be removed from the shared list. Projects that already use it keep their copy.`, confirmLabel: 'Delete shared connection', danger: true });
  if (!ok) { if (apiUI && apiUI.view === 'list') renderApisModal(); return; }
  try {
    await postJson('/api/apis/shared/delete', { id });
    sharedApis = (Array.isArray(sharedApis) ? sharedApis : []).filter((item) => item.id !== id);
    toast(`Deleted shared connection “${shared.name}”.`, 'info', 3000);
  } catch (error) {
    sharedApiError = error.message || 'Could not delete the shared connection.';
  }
  if (apiUI && apiUI.view === 'list') renderApisModal();
}

function renderApisModal() {
  if (!apiUI) return;
  if (apiUI.view === 'form') {
    showModal(apiEditorHtml(), { type: 'api-connection-form' });
    bindApiEditor();
    return;
  }
  showModal(apiListHtml(), { type: 'api-connections' });
}

function apiListHtml() {
  const connections = Array.isArray(state.project.api_connections) ? state.project.api_connections : [];
  const shared = Array.isArray(sharedApis) ? sharedApis : [];
  const sharedIds = new Set(shared.map((item) => item.id));
  const tokenExample = '${API_TOKEN}';
  const rows = connections.map((conn) => `<div class="conn-row">
    <span class="conn-ico api">${icon('api', 17)}</span>
    <div class="conn-info"><div class="conn-name">${esc(conn.name)}</div><div class="conn-detail" title="${esc(apiConnectionDetail(conn))}">${esc(apiConnectionDetail(conn))}</div>${conn.shared_id && sharedIds.has(conn.shared_id) ? '<div class="conn-detail">From shared connection</div>' : ''}</div>
    <div class="conn-actions">
      <button type="button" class="btn btn-secondary btn-sm" data-action="api-use" data-id="${esc(conn.id)}" title="Add a workflow step that loads from this API">${icon('plus', 13)} Use</button>
      <button type="button" class="icon-btn" data-action="api-edit" data-id="${esc(conn.id)}" title="Edit API connection">${icon('edit', 16)}</button>
      <button type="button" class="icon-btn danger-hover" data-action="api-delete" data-id="${esc(conn.id)}" title="Delete API connection">${icon('trash', 16)}</button>
    </div>
  </div>`).join('');
  const sharedRows = shared.map((conn) => `<div class="conn-row">
    <span class="conn-ico api">${icon('api', 17)}</span>
    <div class="conn-info"><div class="conn-name">${esc(conn.name)}</div><div class="conn-detail" title="${esc(apiConnectionDetail(conn))}">${esc(apiConnectionDetail(conn))}</div></div>
    <div class="conn-actions">
      <button type="button" class="btn btn-secondary btn-sm" data-action="api-shared-add" data-id="${esc(conn.id)}" title="Add a copy of this shared connection to the project">${icon('plus', 13)} Add to project</button>
      <button type="button" class="icon-btn" data-action="api-shared-edit" data-id="${esc(conn.id)}" title="Edit shared connection">${icon('edit', 16)}</button>
      <button type="button" class="icon-btn danger-hover" data-action="api-shared-delete" data-id="${esc(conn.id)}" title="Delete shared connection">${icon('trash', 16)}</button>
    </div>
  </div>`).join('');
  return `<div class="modal-backdrop"><div class="modal connections-modal" role="dialog" aria-modal="true" aria-label="API connections">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon" style="color:#6d28d9;background:#ede9fe">${icon('api', 18)}</span><div><h3>API connections</h3><p>Saved with this project. Use them in Load from API and Send to API steps. Shared connections live in the app data folder.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close">${icon('x', 18)}</button></div>
    <div class="modal-body">
      ${connections.length ? `<div class="conn-list">${rows}</div><p class="field-hint" style="margin-top:12px">REST and Airtable tokens, passwords, and header values are stored in the project file unless you enter an environment variable such as <code>${esc(tokenExample)}</code>. Google Sheets and BigQuery use a service account key. Set environment variables in your environment or in a <code>.env</code> file in the project folder. GET requests run in preview and Run. POST, PUT, PATCH, and DELETE requests run only when you press Run. Google writes run only when Allow writes is on and you press Run.</p>` : `<div class="conn-empty"><span class="state-icon" style="color:#6d28d9;background:#ede9fe">${icon('api', 23)}</span><h3>No API connections saved yet</h3><p>Add a REST API, Google Sheets, Google BigQuery, or Airtable connection. A Load from API step can read JSON, XML, CSV, Google Sheets ranges, BigQuery queries, or Airtable records.</p></div>`}
      <div class="form-section-row" style="margin-top:18px"><span class="form-section-title">Shared connections</span><span class="count-badge">${shared.length}</span></div>
      ${sharedApiError ? callout(esc(sharedApiError), 'warn', 'alert') : ''}
      ${shared.length ? `<div class="conn-list">${sharedRows}</div><p class="field-hint" style="margin-top:10px">Shared connections are saved in the app data folder for all projects. Secrets in a shared connection must use environment variables such as <code>${esc(tokenExample)}</code>.</p>` : `<p class="field-hint">${sharedApis === null ? 'Loading shared connections…' : `No shared connections yet. Use <strong>Save to shared list</strong> in the connection editor. Secrets must use environment variables such as <code>${esc(tokenExample)}</code>.`}</p>`}
    </div>
    <div class="modal-foot conn-foot">
      <button type="button" class="btn btn-secondary" data-action="api-add">${icon('plus', 15)} New API connection</button>
      <span class="spacer"></span>
      <button type="button" class="btn btn-ghost" data-action="modal-close">Close</button>
    </div>
  </div></div>`;
}

function openApiEditor(existingId = null, options = {}) {
  if (!state.project) return;
  let draft;
  let editingId = null;
  if (existingId) {
    const existing = apiConnectionById(existingId);
    if (!existing) return;
    draft = clone(existing);
    if (!draft.provider) draft.provider = 'rest';
    if (draft.credentials === undefined) draft.credentials = '';
    if (!Array.isArray(draft.headers)) draft.headers = [];
    if (draft.verify_tls === undefined) draft.verify_tls = true;
    if (draft.allow_writes === undefined) draft.allow_writes = false;
    editingId = existingId;
  } else {
    draft = defaultApiDraft();
  }
  apiUI = {
    view: 'form', draft, editingId, editingSharedId: null, forStepId: options.forStepId || null, backToList: !!options.backToList,
    onSaved: typeof options.onSaved === 'function' ? options.onSaved : null, sampleStepId: '',
    error: '', testState: null, testing: false
  };
  renderApisModal();
}

function openSharedEditor(sharedId) {
  if (!state.project) return;
  const shared = (Array.isArray(sharedApis) ? sharedApis : []).find((item) => item.id === sharedId);
  if (!shared) return;
  const draft = cleanApiDraft(clone(shared));
  draft.id = '';
  draft.shared_id = shared.id;
  apiUI = {
    view: 'form', draft, editingId: null, editingSharedId: shared.id, forStepId: null, backToList: true,
    onSaved: null, sampleStepId: '', error: '', testState: null, testing: false
  };
  renderApisModal();
}

function apiEditorSampleSteps() {
  if (!apiUI || apiUI.view !== 'form' || apiUI.draft.provider !== 'rest' || apiUI.editingSharedId || !apiUI.editingId) return [];
  const steps = Array.isArray(state.project.steps) ? state.project.steps : [];
  return steps.filter((item) => item.type === 'api' && (item.config || {}).connection === apiUI.editingId && String((item.config || {}).method || 'GET').toUpperCase() === 'GET');
}

function apiEditorSampleStep() {
  const steps = apiEditorSampleSteps();
  const stepId = String((apiUI && apiUI.sampleStepId) || '');
  return steps.find((item) => item.id === stepId) || null;
}

function apiEditorHtml() {
  const draft = apiUI.draft;
  const provider = Object.prototype.hasOwnProperty.call(API_PROVIDER_LABEL, draft.provider) ? draft.provider : 'rest';
  const rest = provider === 'rest';
  const auth = draft.auth_type || 'none';
  const editingShared = !!apiUI.editingSharedId;
  const title = editingShared ? 'Edit shared connection' : (apiUI.editingId ? 'Edit API connection' : 'New API connection');
  const tokenExample = '${API_TOKEN}';
  const passwordExample = '${API_PASSWORD}';
  const keyExample = '${API_KEY}';
  const credentialExample = '${GOOGLE_SERVICE_ACCOUNT_JSON}';
  const sharedLink = !editingShared && draft.shared_id
    ? (Array.isArray(sharedApis) ? sharedApis.find((item) => item.id === draft.shared_id) || null : { id: draft.shared_id, name: draft.name || '' })
    : null;
  let fields = `<div class="form-block"><label class="field-label" for="apiConnName">Connection name</label><input id="apiConnName" class="text-input" value="${esc(draft.name || '')}" placeholder="Sales API" maxlength="80" autocomplete="off" spellcheck="false"></div>`;
  if (editingShared) {
    fields += `<div class="form-tip" style="margin-bottom:10px">${icon('info', 15)}<span>Shared connection “${esc(draft.name || '')}” in the app data folder. Your change applies to every project that adds this shared connection. Copies already in other projects stay the same until you update them.</span></div>`;
  } else if (sharedLink) {
    fields += `<div class="form-tip" style="margin-bottom:10px">${icon('info', 15)}<span>Copied from shared connection “${esc(sharedLink.name)}”. <strong>Update shared connection</strong> changes the shared copy for all projects. <strong>Save connection</strong> changes only this project copy.</span></div>`;
  }
  fields += fieldHtml('Connector', selectHtml('apiProvider', [
    { value: 'rest', label: 'REST API (JSON, XML, or CSV)' }, { value: 'google_sheets', label: 'Google Sheets' }, { value: 'bigquery', label: 'Google BigQuery' }, { value: 'airtable', label: 'Airtable' }
  ], provider), 'Google Sheets and BigQuery sign in with a Google service account. Airtable uses a personal access token.');
  if (rest) {
    fields += fieldHtml('Base URL', `<input id="apiBaseUrl" class="text-input" value="${esc(draft.base_url || '')}" placeholder="https://api.example.com/v1" autocomplete="off" spellcheck="false">`, 'Start with <code>http://</code> or <code>https://</code>. Include the base path; each step adds its own path.');
    fields += fieldHtml('Authentication', selectHtml('apiAuthType', [
      { value: 'none', label: 'No authentication' }, { value: 'bearer', label: 'Bearer token' }, { value: 'basic', label: 'Basic auth' }, { value: 'header', label: 'API key header' }
    ], auth));
    if (auth === 'bearer') {
      fields += fieldHtml('Bearer token', `<input id="apiToken" class="text-input" type="password" value="${esc(draft.token || '')}" placeholder="Token or ${esc(tokenExample)}" autocomplete="new-password" spellcheck="false">`, `Stored in the project file. To keep it out of the file, enter <code>${esc(tokenExample)}</code> and set it in your environment or in a <code>.env</code> file in the project folder.`);
    } else if (auth === 'basic') {
      fields += fieldHtml('User name', `<input id="apiUsername" class="text-input" value="${esc(draft.username || '')}" placeholder="api_user" autocomplete="off" spellcheck="false">`);
      fields += fieldHtml('Password', `<input id="apiPassword" class="text-input" type="password" value="${esc(draft.password || '')}" placeholder="Password or ${esc(passwordExample)}" autocomplete="new-password" spellcheck="false">`, `Stored in the project file. To keep it out of the file, enter <code>${esc(passwordExample)}</code> and set it in your environment or in a <code>.env</code> file in the project folder.`);
    } else if (auth === 'header') {
      fields += fieldHtml('Header name', `<input id="apiHeaderName" class="text-input" value="${esc(draft.header_name || '')}" placeholder="X-API-Key" autocomplete="off" spellcheck="false">`);
      fields += fieldHtml('Header value', `<input id="apiHeaderValue" class="text-input" type="password" value="${esc(draft.header_value || '')}" placeholder="Key or ${esc(keyExample)}" autocomplete="new-password" spellcheck="false">`, `Stored in the project file. To keep it out of the file, enter <code>${esc(keyExample)}</code> and set it in your environment or in a <code>.env</code> file in the project folder.`);
    }
    const headers = Array.isArray(draft.headers) ? draft.headers : [];
    fields += `<div class="form-block api-kv"><div class="form-section-row"><span class="form-section-title">Extra headers</span><span class="count-badge">${headers.length}</span></div>`;
    headers.forEach((header, i) => {
      fields += `<div class="api-kv-row"><input class="text-input" data-api-header-name="${i}" value="${esc((header && header.name) || '')}" placeholder="Header name" aria-label="Header name" autocomplete="off" spellcheck="false"><input class="text-input" data-api-header-value="${i}" value="${esc((header && header.value) || '')}" placeholder="Header value" aria-label="Header value" autocomplete="off" spellcheck="false"><button type="button" class="icon-btn tiny subtle danger-hover" data-action="api-remove-header" data-index="${i}" title="Remove header">${icon('x', 14)}</button></div>`;
    });
    fields += `<button type="button" class="btn btn-dashed" data-action="api-add-header">${icon('plus', 15)} Add header</button><p class="field-hint">Sent with every request. Values can use environment variables, such as <code>${esc(keyExample)}</code>.</p></div>`;
    if (!editingShared && apiUI.editingId) {
      const sampleSteps = apiEditorSampleSteps();
      if (sampleSteps.length) {
        const sampleItems = [{ value: '', label: 'None — test the base URL only' }].concat(sampleSteps.map((item) => {
          const stepConfig = item.config || {};
          const stepPath = String(stepConfig.path || '').trim() || '(base URL)';
          return { value: item.id, label: `${item.name} · GET ${stepPath}` };
        }));
        const selectedSample = apiEditorSampleStep();
        fields += fieldHtml('Sample request (optional)', selectHtml('apiSampleStep', sampleItems, selectedSample ? selectedSample.id : ''), 'Test connection sends a GET request to the base URL. Pick a GET Load from API step to send that step\'s request with the unsaved connection values above instead, and show the first rows here. Nothing is written.');
      } else {
        fields += `<p class="field-hint" style="margin-bottom:10px">Test connection sends a GET request to the base URL. To test a sample request, add a GET Load from API step that uses this connection.</p>`;
      }
    }
  } else if (provider === 'airtable') {
    const defaultUrl = API_PROVIDER_DEFAULT_URL[provider] || '';
    const airtableExample = '${AIRTABLE_TOKEN}';
    fields += fieldHtml('API base URL (optional)', `<input id="apiBaseUrl" class="text-input" value="${esc(draft.base_url || '')}" placeholder="${esc(defaultUrl)}" autocomplete="off" spellcheck="false">`, `Leave blank to use <code>${esc(defaultUrl)}</code>. Set it only for a proxy or a local test server.`);
    fields += `<div class="form-block"><label class="field-label">Authentication</label><div class="form-tip">${icon('info', 15)}<span>Airtable personal access token. PyMorph sends it as a Bearer token to Airtable.</span></div></div>`;
    fields += fieldHtml('Personal access token', `<input id="apiToken" class="text-input" type="password" value="${esc(draft.token || '')}" placeholder="pat... or ${esc(airtableExample)}" autocomplete="new-password" spellcheck="false">`, `Stored in the project file. To keep it out of the file, enter <code>${esc(airtableExample)}</code> and set it in your environment or in a <code>.env</code> file in the project folder. Give the token the <code>data.records:read</code> scope on the base you want to read.`);
  } else {
    const defaultUrl = API_PROVIDER_DEFAULT_URL[provider] || '';
    fields += fieldHtml('API base URL (optional)', `<input id="apiBaseUrl" class="text-input" value="${esc(draft.base_url || '')}" placeholder="${esc(defaultUrl)}" autocomplete="off" spellcheck="false">`, `Leave blank to use <code>${esc(defaultUrl)}</code>. Set it only for a proxy or a local test server.`);
    fields += `<div class="form-block"><label class="field-label">Authentication</label><div class="form-tip">${icon('info', 15)}<span>Google service account with read-only access unless Allow writes is on. PyMorph signs in with the key below and keeps the access token in memory.</span></div></div>`;
    fields += `<div class="form-block"><label class="field-label" for="apiCredentials">Service account key JSON</label><textarea id="apiCredentials" class="textarea code-textarea" rows="6" spellcheck="false" autocomplete="off" placeholder='{"type": "service_account", ...}'>${esc(draft.credentials || '')}</textarea><p class="field-hint">Paste the Google service account key JSON. To keep the key out of the project file, enter <code>${esc(credentialExample)}</code> and set that variable to the key JSON or to a path such as <code>keys/service-account.json</code>. The key needs the read-only scope for ${esc(API_PROVIDER_LABEL[provider])}, or the write scope when Allow writes is on.</p></div>`;
    fields += `<div class="form-block"><label class="check-line"><input type="checkbox" id="apiGoogleAllowWrites" class="chk" ${draft.allow_writes ? 'checked' : ''}><span>Allow writes (Send to API)</span></label><p class="field-hint">Off by default. When off, the connection keeps the read-only scope. Turn it on to append or update Google Sheets ranges or insert BigQuery rows when you press Run. Preview stays read-only.</p></div>`;
  }
  fields += `<div class="field-row api-field-row">${fieldHtml('Timeout (seconds)', `<input id="apiConnTimeout" class="text-input" type="number" min="1" max="120" value="${esc(draft.timeout_seconds ?? 30)}" autocomplete="off">`)}<div class="form-block"><label class="check-line" style="margin-top:22px"><input type="checkbox" id="apiConnVerifyTls" class="chk" ${draft.verify_tls !== false ? 'checked' : ''}><span>Verify TLS certificates</span></label><p class="field-hint">Turn off only for a local test server.</p></div></div>`;
  const testing = !!apiUI.testing;
  const sampleStep = apiEditorSampleStep();
  const errorHtml = apiUI.error ? `<div class="fb-error show" style="margin:0 0 10px">${esc(apiUI.error)}</div>` : '';
  const test = apiUI.testState;
  const testHtml = test ? `<div class="conn-test show ${test.kind}">${icon(test.kind === 'ok' ? 'check' : 'alert', 15)}<span>${esc(test.message)}</span></div>${test.kind === 'ok' ? apiSampleRowsHtml(test.columns, test.rows) : ''}` : '';
  const backButton = apiUI.backToList
    ? `<button type="button" class="btn btn-ghost" data-action="api-back" ${testing ? 'disabled' : ''}>Back</button>`
    : `<button type="button" class="btn btn-ghost" data-action="modal-close" ${testing ? 'disabled' : ''}>Cancel</button>`;
  return `<div class="modal-backdrop"><div class="modal connections-modal" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <div class="modal-head"><div class="modal-title-wrap"><span class="modal-icon" style="color:#6d28d9;background:#ede9fe">${icon('api', 18)}</span><div><h3>${esc(title)}</h3><p>Saved with this project. Test the connection before you use it in a step.</p></div></div><button type="button" class="icon-btn" data-action="modal-close" title="Close" ${testing ? 'disabled' : ''}>${icon('x', 18)}</button></div>
    <div class="modal-body"><div class="conn-form">${fields}${errorHtml}${testHtml}</div></div>
    <div class="modal-foot conn-foot">
      <button type="button" class="btn btn-secondary" id="apiTestBtn" ${testing ? 'disabled' : ''}>${testing ? '<span class="mini-spinner"></span> Testing…' : `${icon('api', 15)} ${sampleStep ? 'Test sample request' : 'Test connection'}`}</button>
      ${editingShared
        ? `<span class="spacer"></span>${backButton}<button type="button" class="btn btn-primary" id="apiSharedSaveBtn" ${testing ? 'disabled' : ''} title="Update this shared connection for all projects">Update shared connection</button>`
        : `<button type="button" class="btn btn-secondary" id="apiSharedSaveBtn" ${testing ? 'disabled' : ''} title="${sharedLink ? 'Update the shared copy for all projects' : 'Save a copy in the shared list for all projects'}">${sharedLink ? 'Update shared connection' : 'Save to shared list'}</button>
      <span class="spacer"></span>
      ${backButton}
      <button type="button" class="btn btn-primary" id="apiSaveBtn" ${testing ? 'disabled' : ''}>${apiUI.forStepId ? 'Save and use' : 'Save connection'}</button>`}
    </div>
  </div></div>`;
}

function syncApiDraftFromForm() {
  if (!apiUI || apiUI.view !== 'form') return;
  const draft = apiUI.draft;
  const val = (id, fallback) => { const el = document.getElementById(id); return el ? el.value : fallback; };
  const checked = (id) => { const el = document.getElementById(id); return el ? el.checked : undefined; };
  if (document.getElementById('apiConnName')) draft.name = val('apiConnName');
  if (document.getElementById('apiProvider')) draft.provider = val('apiProvider');
  if (document.getElementById('apiBaseUrl')) draft.base_url = val('apiBaseUrl');
  if (document.getElementById('apiCredentials')) draft.credentials = val('apiCredentials');
  if (document.getElementById('apiGoogleAllowWrites')) draft.allow_writes = checked('apiGoogleAllowWrites');
  if (document.getElementById('apiAuthType')) draft.auth_type = val('apiAuthType');
  if (document.getElementById('apiToken')) draft.token = val('apiToken');
  if (document.getElementById('apiUsername')) draft.username = val('apiUsername');
  if (document.getElementById('apiPassword')) draft.password = val('apiPassword');
  if (document.getElementById('apiHeaderName')) draft.header_name = val('apiHeaderName');
  if (document.getElementById('apiHeaderValue')) draft.header_value = val('apiHeaderValue');
  if (document.getElementById('apiConnTimeout')) draft.timeout_seconds = val('apiConnTimeout');
  if (document.getElementById('apiConnVerifyTls')) draft.verify_tls = checked('apiConnVerifyTls');
  if (!Array.isArray(draft.headers)) draft.headers = [];
  $$('[data-api-header-name]').forEach((input) => {
    const index = Number(input.dataset.apiHeaderName);
    if (draft.headers[index]) draft.headers[index].name = input.value;
  });
  $$('[data-api-header-value]').forEach((input) => {
    const index = Number(input.dataset.apiHeaderValue);
    if (draft.headers[index]) draft.headers[index].value = input.value;
  });
}

function validateApiDraft(draft) {
  if (!String(draft.name || '').trim()) return 'Enter a connection name.';
  const provider = Object.prototype.hasOwnProperty.call(API_PROVIDER_LABEL, draft.provider) ? draft.provider : 'rest';
  const base = String(draft.base_url || '').trim();
  if (provider !== 'rest') {
    if (provider === 'airtable') {
      if (!String(draft.token || '').trim()) return 'Enter the Airtable personal access token. You can use an environment variable such as ${AIRTABLE_TOKEN}.';
    } else if (!String(draft.credentials || '').trim()) {
      return 'Enter the Google service account key JSON. You can use an environment variable such as ${GOOGLE_SERVICE_ACCOUNT_JSON}.';
    }
    if (base) {
      let parsed = null;
      try { parsed = new URL(base); } catch (error) { parsed = null; }
      if (!parsed || !['http:', 'https:'].includes(parsed.protocol) || !parsed.hostname) return 'Enter a base URL that starts with http:// or https:// and includes a host name.';
    }
  } else {
    let parsed = null;
    try { parsed = new URL(base); } catch (error) { parsed = null; }
    if (!parsed || !['http:', 'https:'].includes(parsed.protocol) || !parsed.hostname) return 'Enter a base URL that starts with http:// or https:// and includes a host name.';
    if (draft.auth_type === 'bearer' && !String(draft.token || '').trim()) return 'Enter a bearer token. You can use an environment variable such as ${API_TOKEN}.';
    if (draft.auth_type === 'basic' && !String(draft.username || '').trim()) return 'Enter the basic auth user name.';
    if (draft.auth_type === 'header' && !String(draft.header_name || '').trim()) return 'Enter the API key header name.';
    if (draft.auth_type === 'header' && !String(draft.header_value || '').trim()) return 'Enter the API key value. You can use an environment variable such as ${API_KEY}.';
  }
  const timeout = Number(draft.timeout_seconds);
  if (!Number.isInteger(timeout) || timeout < 1 || timeout > 120) return 'Timeout must be a whole number between 1 and 120 seconds.';
  for (const header of (draft.headers || [])) {
    const name = String((header && header.name) || '').trim();
    const value = String((header && header.value) || '');
    if (!name && value.trim()) return 'Enter a name for each extra header.';
  }
  return '';
}

function bindApiEditor() {
  if (!apiUI || apiUI.view !== 'form') return;
  on('apiTestBtn', 'click', testApiFromEditor);
  on('apiSaveBtn', 'click', saveApiFromEditor);
  on('apiSharedSaveBtn', 'click', saveSharedFromEditor);
  on('apiProvider', 'change', (event) => {
    syncApiDraftFromForm();
    const provider = event.target.value;
    apiUI.draft.provider = provider;
    if (provider === 'airtable') apiUI.draft.auth_type = 'bearer';
    else if (provider !== 'rest') apiUI.draft.auth_type = 'service_account';
    else if (!Object.prototype.hasOwnProperty.call(API_AUTH_LABEL, apiUI.draft.auth_type) || apiUI.draft.auth_type === 'service_account') apiUI.draft.auth_type = 'none';
    if (!API_GOOGLE_PROVIDERS.includes(provider)) apiUI.draft.allow_writes = false;
    apiUI.sampleStepId = '';
    apiUI.error = '';
    apiUI.testState = null;
    renderApisModal();
  });
  on('apiAuthType', 'change', (event) => {
    syncApiDraftFromForm();
    apiUI.draft.auth_type = event.target.value;
    apiUI.error = '';
    apiUI.testState = null;
    renderApisModal();
  });
  on('apiSampleStep', 'change', (event) => {
    syncApiDraftFromForm();
    apiUI.sampleStepId = event.target.value;
    apiUI.error = '';
    apiUI.testState = null;
    renderApisModal();
  });
  const nameInput = $('#apiConnName');
  if (nameInput) nameInput.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); if (apiUI && apiUI.editingSharedId) saveSharedFromEditor(); else saveApiFromEditor(); } });
}

async function testApiFromEditor() {
  if (!apiUI || apiUI.view !== 'form' || apiUI.testing) return;
  syncApiDraftFromForm();
  const error = validateApiDraft(apiUI.draft);
  if (error) { apiUI.error = error; apiUI.testState = null; renderApisModal(); return; }
  const context = apiUI;
  const sampleStep = apiEditorSampleStep();
  context.error = '';
  context.testState = null;
  context.testing = true;
  renderApisModal();
  try {
    const payload = { connection: cleanApiDraft(context.draft), project_dir: state.projectDir || null };
    const result = sampleStep
      ? await postJson('/api/apis/sample', { ...payload, config: sampleStep.config || {} })
      : await postJson('/api/apis/test', payload);
    if (apiUI !== context) return;
    context.testing = false;
    const cols = Array.isArray(result.columns) ? result.columns : [];
    const rows = Array.isArray(result.rows) ? result.rows : [];
    const notes = Array.isArray(result.warnings) ? result.warnings : [];
    const message = sampleStep
      ? `Sample request “${sampleStep.name}”: ${result.message || 'Sample read OK.'}${cols.length ? ` Columns: ${cols.join(', ')}.` : ''}${notes.length ? ` ${notes.join(' ')}` : ''}`
      : (result.message || 'Connection works.');
    context.testState = { kind: 'ok', message, columns: cols, rows };
    renderApisModal();
  } catch (error) {
    if (apiUI !== context) return;
    context.testing = false;
    context.testState = { kind: 'error', message: error.message || 'Could not connect.' };
    renderApisModal();
  }
}

function saveApiFromEditor() {
  if (!apiUI || apiUI.view !== 'form' || apiUI.testing) return;
  syncApiDraftFromForm();
  const error = validateApiDraft(apiUI.draft);
  if (error) { apiUI.error = error; apiUI.testState = null; renderApisModal(); return; }
  if (!Array.isArray(state.project.api_connections)) state.project.api_connections = [];
  const context = apiUI;
  const existingIndex = context.editingId ? state.project.api_connections.findIndex((item) => item.id === context.editingId) : -1;
  const clean = cleanApiDraft(context.draft);
  if (existingIndex >= 0) {
    clean.id = state.project.api_connections[existingIndex].id;
    state.project.api_connections.splice(existingIndex, 1, clean);
  } else {
    clean.id = genApiId();
    state.project.api_connections.push(clean);
  }
  apiUI = null;
  if (context.forStepId) {
    const target = state.project.steps.find((item) => item.id === context.forStepId);
    if (target) {
      target.config = target.config || {};
      target.config.connection = clean.id;
      if (target.type === 'api' && (!target.name || target.name === 'Load from API')) target.name = uniqueStepName(`Load from ${clean.name}`, target.id);
      if (target.type === 'api_export' && (!target.name || target.name === 'Send to API')) target.name = uniqueStepName(`Send to ${clean.name}`, target.id);
    }
  }
  markDirty();
  if (typeof context.onSaved === 'function') {
    try { context.onSaved(clean); } catch (error) { /* ignore */ }
  }
  if (context.forStepId) {
    hideModal();
    state.selectedId = context.forStepId;
    renderAll();
    executeRun(false);
    toast(`Saved “${clean.name}”. Pick a method and path, then preview.`, 'success', 3800);
  } else if (context.backToList) {
    apiUI = { view: 'list' };
    renderApisModal();
    renderAll();
    schedulePreview(80);
    toast(`Saved API connection “${clean.name}”.`, 'success', 3000);
  } else {
    hideModal();
    renderAll();
    schedulePreview(80);
    toast(`Saved API connection “${clean.name}”.`, 'success', 3000);
  }
}

function linkedSharedId() {
  if (!apiUI || !apiUI.draft) return '';
  const id = String(apiUI.draft.shared_id || '').trim();
  if (!id) return '';
  if (sharedApis === null) return id;
  return (Array.isArray(sharedApis) && sharedApis.some((item) => item.id === id)) ? id : '';
}

async function saveSharedFromEditor() {
  if (!apiUI || apiUI.view !== 'form' || apiUI.testing) return;
  syncApiDraftFromForm();
  const error = validateApiDraft(apiUI.draft);
  if (error) { apiUI.error = error; apiUI.testState = null; renderApisModal(); return; }
  const context = apiUI;
  const sharedId = String(context.editingSharedId || linkedSharedId() || '').trim();
  if (sharedId) {
    const name = String(context.draft.name || '').trim();
    const ok = await confirmDialog({
      title: 'Update this shared connection?',
      message: `“${name}” in the shared list changes for all projects. Copies already in other projects stay the same until you update them.`,
      confirmLabel: 'Update shared connection'
    });
    if (!ok) { if (apiUI === context) renderApisModal(); return; }
    if (apiUI !== context) return;
  }
  context.error = '';
  context.testState = null;
  context.testing = true;
  renderApisModal();
  try {
    const payload = cleanApiDraft(context.draft);
    if (sharedId) payload.id = sharedId;
    const result = await postJson('/api/apis/shared/save', { connection: payload });
    if (apiUI !== context) return;
    const savedShared = result.connection || null;
    const savedId = (savedShared && savedShared.id) || sharedId;
    const savedName = (savedShared && savedShared.name) || context.draft.name;
    context.testing = false;
    sharedApis = null;
    loadSharedApis();
    if (context.editingSharedId) {
      apiUI = { view: 'list' };
      renderApisModal();
      renderAll();
      schedulePreview(80);
      toast(`Updated shared connection “${savedName}”.`, 'success', 3200);
      return;
    }
    if (sharedId) {
      context.draft.shared_id = savedId;
      const list = Array.isArray(state.project.api_connections) ? state.project.api_connections : [];
      const index = context.editingId ? list.findIndex((item) => item.id === context.editingId) : -1;
      if (index >= 0) {
        const clean = cleanApiDraft(context.draft);
        clean.id = list[index].id;
        clean.shared_id = savedId;
        list.splice(index, 1, clean);
        markDirty();
        renderAll();
        schedulePreview(80);
      }
      context.testState = { kind: 'ok', message: `Updated shared connection “${savedName}”.` };
    } else {
      context.testState = { kind: 'ok', message: `Saved “${savedName}” to shared connections.` };
    }
    renderApisModal();
  } catch (error) {
    if (apiUI !== context) return;
    context.testing = false;
    context.error = error.message || 'Could not save to shared connections.';
    renderApisModal();
  }
}

async function deleteApiById(id) {
  const conn = apiConnectionById(id);
  if (!conn) return;
  const referencing = state.project.steps.filter((item) => (item.type === 'api' || item.type === 'api_export') && (item.config || {}).connection === id);
  let message = `“${conn.name}” will be removed from this project.`;
  if (referencing.length) {
    message = `“${conn.name}” is used by ${referencing.length === 1 ? `“${referencing[0].name}”` : `${referencing.length} steps`}. If you delete it, ${referencing.length === 1 ? 'that step' : 'those steps'} cannot run until you choose another connection.`;
  }
  const ok = await confirmDialog({ title: 'Delete this API connection?', message, confirmLabel: 'Delete API connection', danger: true });
  if (!ok) { openApisModal(); return; }
  state.project.api_connections = (state.project.api_connections || []).filter((item) => item.id !== id);
  markDirty();
  renderAll();
  schedulePreview(80);
  openApisModal();
  toast(`Deleted API connection “${conn.name}”.`, 'info', 3000);
}

function addApiStepFromConnection(conn) {
  if (!state.project || !conn) return;
  hideModal();
  addStep('api', state.project.steps.length, {
    name: uniqueStepName(`Load from ${conn.name}`),
    config: defaultApiConfig(conn.id)
  });
  const provider = apiProvider(conn);
  const hint = provider === 'google_sheets' ? 'Pick a sheet and range, then preview.' : (provider === 'bigquery' ? 'Write a SQL query, then preview.' : 'Pick a method and path, then preview.');
  toast(`Added an API step for “${conn.name}”. ${hint}`, 'info', 4200);
}

/* ---------------------------------------------------------------- Uploads */

async function uploadFileToServer(file, baseDir) {
  if (!file) throw new Error('No file was selected.');
  if (file.size > 100 * 1024 * 1024) throw new Error('The file is larger than 100 MB.');
  const ext = `.${String(file.name.split('.').pop() || '').toLowerCase()}`;
  if (!DATA_EXTS.includes(ext)) throw new Error(`This file type (${ext || 'no extension'}) is not supported. Use CSV, TSV, TXT, JSON, XML, Parquet, or Excel.`);
  const params = new URLSearchParams({ filename: file.name });
  if (baseDir) params.set('base_dir', baseDir);
  let response;
  try {
    response = await fetch(`/api/upload?${params.toString()}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
  } catch (error) {
    throw new Error('Cannot reach the local Python server. Is PyMorph Studio still running?');
  }
  const text = await response.text();
  let data = null;
  if (text) { try { data = JSON.parse(text); } catch (error) { data = null; } }
  if (!response.ok) throw new Error((data && data.error) || `Upload failed (${response.status}).`);
  return data.rel || data.path;
}

async function handleUploadInputChange() {
  const input = $('#uploadInput');
  const file = input.files && input.files[0];
  input.value = '';
  if (!file || !fb) return;
  const browser = fb;
  setBrowserError('');
  try {
    const path = await uploadFileToServer(file, browser.baseDir);
    if (fb !== browser) return;
    resolveBrowserWithPath(path);
  } catch (error) {
    if (fb === browser) setBrowserError(error.message);
  }
}

async function uploadAndAddSource(file) {
  if (!file || !state.project) return;
  toast(`Uploading ${file.name}…`, 'info', 1800);
  try {
    const baseDir = state.path ? state.projectDir : null;
    const path = await uploadFileToServer(file, baseDir);
    addSourceStepAt(path, state.project.steps.length);
  } catch (error) {
    toast(`Upload failed: ${error.message}`, 'error', 5500);
  }
}

/* ---------------------------------------------------------------- Actions */

document.addEventListener('click', async (event) => {
  const target = event.target.closest('[data-action]');
  if (!target) return;
  const action = target.dataset.action;
  const step = getSelectedStep();
  try {
    if (action === 'help-tab') { if (helpUI) { helpUI.tab = target.dataset.tab || 'project'; renderHelpContent(); } return; }
    if (action === 'toggle-group') { toggleGroup(target.dataset.id); return; }
    if (action === 'delete-group') { deleteGroup(target.dataset.id); return; }
    if (action === 'add-group') { openGroupModal(); return; }
    if (action === 'delete-note') {
      if (!state.project) return;
      ensureProjectMeta();
      state.project.notes = (state.project.notes || []).filter((item) => item.id !== target.dataset.id);
      markDirty();
      renderFlowNotes();
      return;
    }
    if (action === 'choose-template') {
      const templateId = target.dataset.template;
      hideModal();
      if (templateId === 'blank') await newProjectFlow();
      else await applyProjectTemplate(templateId);
      return;
    }
    if (action === 'open-recent') {
      const recentPath = target.dataset.path;
      if (!recentPath) return;
      fb = null;
      hideModal();
      if (await discardIfDirty()) await openProjectByPath(recentPath);
      return;
    }
    if (action === 'dashboard-open') {
      const dashboardPath = target.dataset.path;
      if (!dashboardPath) return;
      cancelModal();
      if (await discardIfDirty()) await openProjectByPath(dashboardPath);
      return;
    }
    if (action === 'restore-backup') { await restoreBackupFromButton(target); return; }
    if (action === 'undo') { undoProject(); return; }
    if (action === 'redo') { redoProject(); return; }
    if (action === 'set-preview-limit') {
      const limit = Math.max(1, Math.min(2000, Number(target.dataset.limit) || PREVIEW_LIMIT));
      if (limit !== state.previewLimit) {
        state.previewLimit = limit;
        executeRun(false);
      }
      return;
    }
    if (action === 'select-step') {
      if ((event.ctrlKey || event.metaKey || event.shiftKey) && state.project) toggleMultiSelect(target.dataset.id);
      else selectStep(target.dataset.id);
      return;
    }
    if (action === 'open-add') { openAddStepModal(target.dataset.index !== undefined ? Number(target.dataset.index) : null); return; }
    if (action === 'choose-step-type') { handleChooseStepType(target.dataset.type); return; }
    if (action === 'move-step') { moveSelectedStep(Number(target.dataset.dir || 0)); return; }
    if (action === 'duplicate-step') { duplicateSelectedStep(); return; }
    if (action === 'copy-step') { copySelectedStep(); return; }
    if (action === 'delete-step') { await deleteSelectedStep(); return; }
    if (action === 'modal-close') { cancelModal(); return; }
    if (action === 'empty-load') { await loadDataFileAsNewStep(); return; }
    if (action === 'load-demo') {
      if (!(await discardIfDirty())) return;
      await openProjectByPath(DEMO_PATH);
      return;
    }
    if (action === 'fb-shortcut') { if (fb && fb.dir !== target.dataset.path) loadBrowserDir(target.dataset.path); return; }
    if (action === 'fb-up') { if (fb && fb.parent) loadBrowserDir(fb.parent); return; }
    if (action === 'fb-cancel') { cancelModal(); return; }
    if (action === 'fb-upload') {
      const input = $('#uploadInput');
      input.accept = DATA_EXTS.join(',');
      input.click();
      return;
    }
    if (action === 'manage-connections') { openConnectionsModal(); return; }
    if (action === 'manage-apis') { openApisModal(); return; }
    if (action === 'add-param') {
      if (!state.project) return;
      if (!Array.isArray(state.project.params)) state.project.params = [];
      const used = new Set(state.project.params.map((item) => item && item.name));
      let number = state.project.params.length + 1;
      let name = `param_${number}`;
      while (used.has(name)) { number += 1; name = `param_${number}`; }
      state.project.params.push({ name, default: '', description: '' });
      markDirty();
      renderInspector();
      return;
    }
    if (action === 'remove-param') {
      if (!state.project || !Array.isArray(state.project.params)) return;
      state.project.params.splice(Number(target.dataset.index), 1);
      markDirty();
      renderInspector();
      return;
    }
    if (action === 'history-refresh') { await refreshHistoryModal(); return; }
    if (action === 'api-add') { openApiEditor(null, { backToList: true }); return; }
    if (action === 'api-edit') {
      const conn = apiConnectionById(target.dataset.id);
      if (conn) openApiEditor(conn.id, { backToList: true });
      return;
    }
    if (action === 'api-delete') { await deleteApiById(target.dataset.id); return; }
    if (action === 'api-use') {
      const conn = apiConnectionById(target.dataset.id);
      if (conn) addApiStepFromConnection(conn);
      return;
    }
    if (action === 'api-shared-edit') { openSharedEditor(target.dataset.id); return; }
    if (action === 'api-shared-add') { await addSharedApiToProject(target.dataset.id); return; }
    if (action === 'api-shared-delete') { await deleteSharedApi(target.dataset.id); return; }
    if (action === 'api-back') { apiUI = { view: 'list' }; renderApisModal(); loadSharedApis(); return; }
    if (action === 'api-add-header' || action === 'api-remove-header') {
      if (apiUI && apiUI.view === 'form') {
        syncApiDraftFromForm();
        if (!Array.isArray(apiUI.draft.headers)) apiUI.draft.headers = [];
        if (action === 'api-add-header') apiUI.draft.headers.push({ name: '', value: '' });
        else apiUI.draft.headers.splice(Number(target.dataset.index), 1);
        apiUI.error = '';
        apiUI.testState = null;
        renderApisModal();
      }
      return;
    }
    if (action === 'conn-add') { openConnectionEditor(target.dataset.kind || 'sqlite', null, { backToList: true }); return; }
    if (action === 'conn-edit') {
      const conn = dbConnectionById(target.dataset.id);
      if (conn) openConnectionEditor(conn.kind, conn.id, { backToList: true });
      return;
    }
    if (action === 'conn-delete') { await deleteConnectionById(target.dataset.id); return; }
    if (action === 'conn-use') {
      const conn = dbConnectionById(target.dataset.id);
      if (conn) addDatabaseStepFromConnection(conn);
      return;
    }
    if (action === 'conn-back') { connUI = { view: 'list' }; renderConnectionsModal(); return; }
    if (action === 'conn-browse') { await browseConnectionFile(); return; }
    if (action === 'flow-zoom-in') { setFlowZoom(state.flowZoom + 0.1); return; }
    if (action === 'flow-zoom-out') { setFlowZoom(state.flowZoom - 0.1); return; }
    if (action === 'flow-zoom-fit') { fitFlowToScreen(); return; }
    if (action === 'flow-auto-layout') { toggleCompactFlow(); return; }
    if (action === 'multi-clear') { clearMultiSelect(); return; }
    if (action === 'multi-duplicate') { multiDuplicateSteps(); return; }
    if (action === 'multi-toggle') { multiToggleSteps(); return; }
    if (action === 'multi-delete') { await multiDeleteSteps(); return; }
    if (action === 'bundle-export') { openBundleExportModal(); return; }
    if (action === 'bundle-import') { openBundleImportModal(); return; }
    if (action === 'workflow-docs-export') { openWorkflowDocsModal(); return; }
    if (action === 'compare-backup') { await compareBackupFromButton(target); return; }
    if (action === 'secret-delete') { await deleteSecretByName(target.dataset.name); return; }
    if (!step) return;
    const index = stepIndex(step);
    if (action === 'toggle-step-enabled') {
      step.disabled = !step.disabled;
      if (!step.disabled) delete step.disabled;
      markDirty();
      renderAll();
      executeRun(false);
      return;
    }
    if (action === 'sort-preview') {
      const column = target.dataset.col;
      if (!column) return;
      if (!state.previewSort || state.previewSort.column !== column) state.previewSort = { column, dir: 'asc' };
      else if (state.previewSort.dir === 'asc') state.previewSort = { column, dir: 'desc' };
      else state.previewSort = null;
      state.cellSelection = null;
      renderPreview();
      return;
    }
    if (action === 'select-cell') {
      const rowNum = Number(target.dataset.row);
      const colNum = Number(target.dataset.col);
      if (!Number.isFinite(rowNum) || !Number.isFinite(colNum)) return;
      if (event.shiftKey && state.cellSelection) state.cellSelection = { anchorRow: state.cellSelection.anchorRow, anchorCol: state.cellSelection.anchorCol, row: rowNum, col: colNum };
      else state.cellSelection = { anchorRow: rowNum, anchorCol: colNum, row: rowNum, col: colNum };
      updateCellSelectionUI();
      return;
    }

    if (action === 'api-new-connection' && (step.type === 'api' || step.type === 'api_export')) { openApiEditor(null, { forStepId: step.id }); return; }
    if (action === 'api-export-add-param' && step.type === 'api_export') {
      if (!Array.isArray(step.config.params)) step.config.params = [];
      syncApiExportParamsFromForm(step);
      step.config.params.push({ name: '', value: '' });
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'api-export-remove-param' && step.type === 'api_export') {
      syncApiExportParamsFromForm(step);
      if (Array.isArray(step.config.params)) step.config.params.splice(Number(target.dataset.index), 1);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'api-add-param' && step.type === 'api') {
      if (!Array.isArray(step.config.params)) step.config.params = [];
      syncApiParamsFromForm(step);
      step.config.params.push({ name: '', value: '' });
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'api-remove-param' && step.type === 'api') {
      syncApiParamsFromForm(step);
      if (Array.isArray(step.config.params)) step.config.params.splice(Number(target.dataset.index), 1);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'plugin-add-param' && step.type === 'plugin') {
      const config = step.config;
      if (!config.params || typeof config.params !== 'object' || Array.isArray(config.params)) config.params = {};
      let n = Object.keys(config.params).length + 1;
      let key = `param_${n}`;
      while (Object.prototype.hasOwnProperty.call(config.params, key)) { n += 1; key = `param_${n}`; }
      config.params[key] = '';
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'plugin-remove-param' && step.type === 'plugin') {
      if (step.config.params && typeof step.config.params === 'object' && !Array.isArray(step.config.params)) delete step.config.params[target.dataset.key];
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }

    if (action === 'db-new-connection' && (step.type === 'database' || step.type === 'db_export')) { openConnectionEditor('sqlite', null, { forStepId: step.id }); return; }
    if (action === 'db-tables-retry' && step.type === 'database') {
      const conn = dbConnectionById(step.config.connection);
      if (conn) { fetchDbTables(conn, { force: true }); renderInspector(); }
      return;
    }
    if (action === 'refresh-db' && step.type === 'database') { schedulePreview(0); return; }
    if (action === 'add-check-rule' && step.type === 'check') {
      if (!Array.isArray(step.config.checks)) step.config.checks = [];
      step.config.checks.push({ type: 'row_count', op: 'gte', value: 1 });
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'remove-check-rule' && step.type === 'check') {
      if (Array.isArray(step.config.checks)) step.config.checks.splice(Number(target.dataset.index), 1);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }

    if (action === 'insert-column-token' && step.type === 'derive') {
      const ta = document.getElementById('deriveExpression');
      if (!ta) return;
      const token = `[${target.dataset.col}]`;
      const start = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
      const end = typeof ta.selectionEnd === 'number' ? ta.selectionEnd : start;
      ta.value = ta.value.slice(0, start) + token + ta.value.slice(end);
      step.config.expression = ta.value;
      ta.focus();
      const caret = start + token.length;
      try { ta.setSelectionRange(caret, caret); } catch (error) { /* ignore */ }
      markDirty(); renderFlow(false); schedulePreview(420);
      return;
    }
    if (action === 'insert-sql-column' && step.type === 'sql') {
      const ta = document.getElementById('sqlQuery');
      if (!ta) return;
      const token = `"${String(target.dataset.col || '').replace(/"/g, '""')}"`;
      const start = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
      const end = typeof ta.selectionEnd === 'number' ? ta.selectionEnd : start;
      ta.value = ta.value.slice(0, start) + token + ta.value.slice(end);
      step.config.query = ta.value;
      ta.focus();
      const caret = start + token.length;
      try { ta.setSelectionRange(caret, caret); } catch (error) { /* ignore */ }
      markDirty(); renderFlow(false); schedulePreview(420);
      return;
    }

    if (action === 'add-condition' && step.type === 'filter') {
      const columns = inputColumnsAt(index);
      if (!columns.length) return;
      if (!Array.isArray(step.config.conditions)) step.config.conditions = [];
      step.config.conditions.push({ column: columns[0], op: 'eq', value: '' });
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'remove-condition' && step.type === 'filter') {
      if (Array.isArray(step.config.conditions)) step.config.conditions.splice(Number(target.dataset.index), 1);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }

    if (action === 'select-all-columns' && step.type === 'select') {
      step.config.columns = [...inputColumnsAt(index)];
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'select-no-columns' && step.type === 'select') {
      step.config.columns = [];
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'move-col' && step.type === 'select') {
      const columns = inputColumnsAt(index);
      const col = target.dataset.col;
      const direction = Number(target.dataset.dir || 0);
      const current = Array.isArray(step.config.columns) ? step.config.columns : [...columns];
      const valid = current.filter((name) => columns.includes(name));
      const stale = current.filter((name) => !columns.includes(name));
      const from = valid.indexOf(col);
      const to = from + direction;
      if (from < 0 || to < 0 || to >= valid.length) return;
      [valid[from], valid[to]] = [valid[to], valid[from]];
      step.config.columns = [...valid, ...stale];
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'drop-stale-col' && step.type === 'select') {
      step.config.columns = (step.config.columns || []).filter((name) => name !== target.dataset.col);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'drop-stale-rename' && step.type === 'rename') {
      step.config.renames = (step.config.renames || []).filter((item) => !item || item.from !== target.dataset.from);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }

    if (action === 'add-sort-key' && step.type === 'sort') {
      const columns = inputColumnsAt(index);
      if (!columns.length) return;
      if (!Array.isArray(step.config.keys)) step.config.keys = [];
      const used = new Set(step.config.keys.map((key) => key.column));
      const column = columns.find((name) => !used.has(name)) || columns[0];
      step.config.keys.push({ column, direction: 'asc' });
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'remove-sort-key' && step.type === 'sort') {
      if (Array.isArray(step.config.keys)) step.config.keys.splice(Number(target.dataset.index), 1);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'move-sort-key' && step.type === 'sort') {
      const keys = step.config.keys || [];
      const from = Number(target.dataset.index);
      const to = from + Number(target.dataset.dir || 0);
      if (from < 0 || to < 0 || from >= keys.length || to >= keys.length) return;
      [keys[from], keys[to]] = [keys[to], keys[from]];
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }

    if (action === 'add-aggregation' && step.type === 'aggregate') {
      const columns = inputColumnsAt(index);
      if (!Array.isArray(step.config.aggregations)) step.config.aggregations = [];
      const aggs = step.config.aggregations;
      let column = columns[0] || '*';
      let op = columns.length ? 'sum' : 'count';
      const base = aggDefaultName(column, op);
      let name = base;
      let counter = 2;
      while (aggs.some((item) => item && item.as === name)) { name = `${base}_${counter}`; counter += 1; }
      aggs.push({ column, op, as: name });
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'remove-aggregation' && step.type === 'aggregate') {
      if (Array.isArray(step.config.aggregations)) step.config.aggregations.splice(Number(target.dataset.index), 1);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }

    if (action === 'add-join-key' && step.type === 'join') {
      const leftColumns = inputColumnsAt(index);
      const rightColumns = columnsForStep(step.config.right_step);
      if (!leftColumns.length || !rightColumns.length) return;
      if (!Array.isArray(step.config.left_on)) step.config.left_on = [];
      if (!Array.isArray(step.config.right_on)) step.config.right_on = [];
      const usedLeft = new Set(step.config.left_on);
      const usedRight = new Set(step.config.right_on);
      const left = leftColumns.find((name) => !usedLeft.has(name) && rightColumns.includes(name) && !usedRight.has(name))
        || leftColumns.find((name) => !usedLeft.has(name)) || leftColumns[0];
      const right = (rightColumns.includes(left) && !usedRight.has(left)) ? left
        : (rightColumns.find((name) => !usedRight.has(name)) || rightColumns[0]);
      step.config.left_on.push(left);
      step.config.right_on.push(right);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
    if (action === 'remove-join-key' && step.type === 'join') {
      const keyIndex = Number(target.dataset.index);
      if (Array.isArray(step.config.left_on)) step.config.left_on.splice(keyIndex, 1);
      if (Array.isArray(step.config.right_on)) step.config.right_on.splice(keyIndex, 1);
      markDirty(); renderInspector(); renderFlow(false); schedulePreview(70);
      return;
    }
  } catch (error) {
    toast(`Something went wrong: ${error.message || error}`, 'error', 5500);
  }
});

/* ---------------------------------------------------------------- Start-up */

function bindStaticEvents() {
  $('#sidebarAddBtn').addEventListener('click', () => openAddStepModal(null));
  $('#sidebarPasteBtn').addEventListener('click', pasteStep);
  $('#projectOverviewBtn').addEventListener('click', selectProjectOverview);
  $('#newBtn').addEventListener('click', openNewProjectModal);
  $('#helpBtn').addEventListener('click', openHelpModal);
  $('#openBtn').addEventListener('click', openProjectFlow);
  $('#saveBtn').addEventListener('click', saveProject);
  $('#sidebarSaveAs').addEventListener('click', saveProjectAs);
  $('#connectionsBtn').addEventListener('click', openConnectionsModal);
  $('#apisBtn').addEventListener('click', openApisModal);
  $('#undoBtn').addEventListener('click', undoProject);
  $('#redoBtn').addEventListener('click', redoProject);
  $('#runBtn').addEventListener('click', openRunParamsModal);
  $('#historyBtn').addEventListener('click', openHistoryModal);
  const catalogBtn = $('#catalogBtn');
  if (catalogBtn) catalogBtn.addEventListener('click', openCatalogModal);
  const sqlBtn = $('#sqlBtn');
  if (sqlBtn) sqlBtn.addEventListener('click', () => openSqlEditor());
  const dashboardBtn = $('#dashboardBtn');
  if (dashboardBtn) dashboardBtn.addEventListener('click', openDashboardModal);
  const secretsBtn = $('#secretsBtn');
  if (secretsBtn) secretsBtn.addEventListener('click', openSecretsModal);
  const contrastBtn = $('#contrastBtn');
  if (contrastBtn) contrastBtn.addEventListener('click', toggleContrast);
  applyContrastPreference();
  try { state.compactFlow = localStorage.getItem('pymorph:flow-compact') === '1'; } catch (error) { state.compactFlow = false; }
  const addNoteBtn = $('#addNoteBtn');
  if (addNoteBtn) addNoteBtn.addEventListener('click', addFlowNote);
  const restoreDraftBtn = $('#restoreDraftBtn');
  if (restoreDraftBtn) restoreDraftBtn.addEventListener('click', restoreDraft);
  const discardDraftBtn = $('#discardDraftBtn');
  if (discardDraftBtn) discardDraftBtn.addEventListener('click', discardDraft);
  const copyCellsBtn = $('#copyCellsBtn');
  if (copyCellsBtn) copyCellsBtn.addEventListener('click', copySelectionToClipboard);
  const exportPreviewBtn = $('#exportPreviewBtn');
  if (exportPreviewBtn) exportPreviewBtn.addEventListener('click', exportPreviewCsv);
  const compareStepBtn = $('#compareStepBtn');
  if (compareStepBtn) compareStepBtn.addEventListener('click', openDiffModal);
  const stepSearchEl = $('#stepSearch');
  if (stepSearchEl) stepSearchEl.addEventListener('input', (event) => { state.stepSearch = event.target.value; renderSidebar(); });
  const flowNotesEl = $('#flowNotes');
  if (flowNotesEl) flowNotesEl.addEventListener('input', (event) => {
    const area = event.target.closest ? event.target.closest('textarea[data-note-id]') : null;
    if (!area || !state.project) return;
    const note = (state.project.notes || []).find((item) => item.id === area.dataset.noteId);
    if (!note) return;
    note.text = area.value;
    markDirty();
  });
  $('#inspectorScroll').addEventListener('input', (event) => {
    const input = event.target.closest ? event.target.closest('[data-param-index]') : null;
    if (!input || !state.project) return;
    const index = Number(input.dataset.paramIndex);
    const field = input.dataset.field;
    const params = Array.isArray(state.project.params) ? state.project.params : (state.project.params = []);
    if (!params[index] || !['name', 'default', 'description'].includes(field)) return;
    params[index][field] = input.value;
    markDirty();
  });

  const nameInput = $('#projectNameInput');
  nameInput.addEventListener('input', (event) => {
    if (!state.project) return;
    state.project.name = event.target.value;
    markDirty();
    updateDirtyUI();
  });
  nameInput.addEventListener('blur', (event) => {
    if (!state.project) return;
    if (!event.target.value.trim()) {
      event.target.value = 'Untitled project';
      state.project.name = 'Untitled project';
      markDirty();
      updateDirtyUI();
    }
  });

  $('#previewSearch').addEventListener('input', (event) => {
    state.search = event.target.value;
    renderPreview();
  });
  $('#uploadInput').addEventListener('change', handleUploadInputChange);
  $('#modalRoot').addEventListener('mousedown', (event) => {
    if (event.target.classList && event.target.classList.contains('modal-backdrop')) cancelModal();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Tab' && activeModal) {
      const focusable = modalFocusable();
      const modalEl = document.querySelector('#modalRoot .modal');
      if (focusable.length && modalEl) {
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        const current = document.activeElement;
        if (event.shiftKey && (current === first || !modalEl.contains(current))) { event.preventDefault(); last.focus(); return; }
        if (!event.shiftKey && (current === last || !modalEl.contains(current))) { event.preventDefault(); first.focus(); return; }
      }
      return;
    }
    if (event.key === 'Escape' && activeModal) { event.preventDefault(); cancelModal(); return; }
    const multiTyping = ['input', 'textarea', 'select'].includes((event.target && event.target.tagName || '').toLowerCase()) || !!(event.target && event.target.isContentEditable);
    if (!activeModal && (event.key === 'Delete' || event.key === 'Backspace') && !multiTyping && state.selectedIds instanceof Set && state.selectedIds.size > 1) {
      event.preventDefault();
      multiDeleteSteps();
      return;
    }
    if (event.key === 'Escape' && !activeModal && state.selectedIds instanceof Set && state.selectedIds.size > 1) { event.preventDefault(); clearMultiSelect(); return; }
    if (event.key === 'Escape' && !activeModal && state.cellSelection) { event.preventDefault(); clearCellSelection(); return; }
    if (event.key === 'Enter' && activeModal && activeModal.type === 'confirm' && !(event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      const current = activeModal;
      hideModal();
      if (current.resolve) current.resolve(true);
      return;
    }
    const altTag = (event.target && event.target.tagName || '').toLowerCase();
    const altTyping = ['input', 'textarea', 'select'].includes(altTag) || !!(event.target && event.target.isContentEditable);
    if (!activeModal && event.altKey && !event.ctrlKey && !event.metaKey && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
      if (altTyping) return;
      if (getSelectedStep()) { event.preventDefault(); moveSelectedStep(event.key === 'ArrowUp' ? -1 : 1); }
      return;
    }
    if (!(event.ctrlKey || event.metaKey) || activeModal) return;
    const key = String(event.key || '').toLowerCase();
    const targetTag = (event.target && event.target.tagName || '').toLowerCase();
    const typing = ['input', 'textarea', 'select'].includes(targetTag) || !!(event.target && event.target.isContentEditable);
    if (key === 'z' && !typing) { event.preventDefault(); if (event.shiftKey) redoProject(); else undoProject(); }
    else if (key === 'y' && !typing) { event.preventDefault(); redoProject(); }
    else if (key === 'c' && !typing) {
      const selection = window.getSelection ? String(window.getSelection() || '') : '';
      if (state.cellSelection && copySelectionToClipboard()) { event.preventDefault(); return; }
      if (getSelectedStep() && !selection) { event.preventDefault(); copySelectedStep(); }
    }
    else if (key === 'v' && !typing) { if (state.stepClipboard) { event.preventDefault(); pasteStep(); } }
    else if (key === 's') { event.preventDefault(); if (event.shiftKey) saveProjectAs(); else saveProject(); }
    else if (key === 'o') { event.preventDefault(); openProjectFlow(); }
    else if (key === 'enter') { event.preventDefault(); openRunParamsModal(); }
  });

  document.addEventListener('dragstart', (event) => {
    if (activeModal || !state.project) return;
    const card = event.target && event.target.closest ? event.target.closest('.step-link, .flow-card') : null;
    if (!card || !card.dataset.id) return;
    if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files')) return;
    dragUI = { id: card.dataset.id, overId: null, position: null };
    card.classList.add('is-dragging');
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = 'move';
      try { event.dataTransfer.setData('text/plain', dragUI.id); } catch (error) { /* ignore */ }
    }
  });
  document.addEventListener('dragover', (event) => {
    if (!dragUI) return;
    const card = event.target && event.target.closest ? event.target.closest('.step-link, .flow-card') : null;
    if (!card || !card.dataset.id) return;
    if (card.dataset.id === dragUI.id) {
      dragUI.overId = null;
      dragUI.position = null;
      $$('.drop-before, .drop-after').forEach((el) => el.classList.remove('drop-before', 'drop-after'));
      return;
    }
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
    const rect = card.getBoundingClientRect();
    const horizontal = card.classList.contains('flow-card');
    const position = horizontal
      ? (event.clientX > rect.left + rect.width / 2 ? 'after' : 'before')
      : (event.clientY > rect.top + rect.height / 2 ? 'after' : 'before');
    if (dragUI.overId !== card.dataset.id || dragUI.position !== position) {
      $$('.drop-before, .drop-after').forEach((el) => el.classList.remove('drop-before', 'drop-after'));
      dragUI.overId = card.dataset.id;
      dragUI.position = position;
      card.classList.add(position === 'after' ? 'drop-after' : 'drop-before');
    }
  });
  document.addEventListener('drop', (event) => {
    if (!dragUI) return;
    if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files')) return;
    event.preventDefault();
    event.stopPropagation();
    const { id, overId, position } = dragUI;
    dragUI = null;
    clearDropMarks();
    if (overId && overId !== id && position) {
      const changed = reorderStep(id, overId, position);
      if (changed) {
        markDirty();
        renderAll();
        executeRun(false);
      }
    }
  });
  document.addEventListener('dragend', () => {
    dragUI = null;
    clearDropMarks();
  });

  window.addEventListener('beforeunload', (event) => {
    if (state.dirty) {
      saveDraftNow();
      event.preventDefault();
      event.returnValue = '';
    }
  });

  window.addEventListener('dragenter', (event) => {
    if (!event.dataTransfer || !Array.from(event.dataTransfer.types || []).includes('Files')) return;
    event.preventDefault();
    if (!activeModal) $('#dropOverlay').classList.add('show');
  });
  window.addEventListener('dragover', (event) => {
    if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files')) event.preventDefault();
  });
  window.addEventListener('dragleave', (event) => {
    if (event.relatedTarget === null) $('#dropOverlay').classList.remove('show');
  });
  window.addEventListener('drop', (event) => {
    $('#dropOverlay').classList.remove('show');
    if (!event.dataTransfer || !event.dataTransfer.files || !event.dataTransfer.files.length) return;
    event.preventDefault();
    if (activeModal) return;
    uploadAndAddSource(event.dataTransfer.files[0]);
  });
}

function showFatal(error) {
  const message = error && error.message ? error.message : String(error);
  const body = $('#previewBody');
  if (body) {
    body.innerHTML = `<div class="state-pane"><span class="state-icon error">${icon('alert', 23)}</span><h3>Could not start PyMorph Studio</h3><p class="error-message">${esc(message)}</p><p>Make sure the local Python server is running, then reload this page.</p></div>`;
  }
  const head = $('#inspectorHead');
  const scroll = $('#inspectorScroll');
  if (head) head.innerHTML = '';
  if (scroll) scroll.innerHTML = '';
}

async function init() {
  hydrateIcons();
  bindStaticEvents();
  updateRunButton();
  try {
    const data = await api('/api/state');
    adoptState(data, { selectDefault: true, keepDraft: true });
    checkDraftBanner();
  } catch (error) {
    showFatal(error);
  }
}

init();
