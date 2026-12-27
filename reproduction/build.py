from pathlib import Path
import csv
import io
import zipfile
from collections import Counter
import numpy as np
import pandas as pd
from source_io import fetch

URL = 'https://publish.data.ca.gov/dataset/21d7fd1d-9f9b-4ab5-81cb-a88a767deb84/resource/1cc571c2-f761-4101-931e-c570578c5a21/download/calwatrs-geospatial.zip'
TARGET = 'cancelled_or_rejected'
ID = 'APP_IDENTIFICATION_NUMBER'
TIME = 'APP_APPLIED_DATE'
FEATURES = ['WR_APP_CLAIM_TYPE', 'WR_APP_SUBTYPE', 'DIVERSION_IN_DELTA', 'POLY_COUNTY', 'POLY_HUC8', 'POLY_BASIN_NAME', 'POLY_WATERSHED_NAME', 'POLY_LATITUDE', 'POLY_LONGITUDE']
OUT_COLUMNS = [ID, TIME] + FEATURES + [TARGET]
APP_SOURCE_COLUMNS = {'WR_APP_CLAIM_TYPE': 'WR_APP_CLAIM_TYPE', 'WR_APP_SUBTYPE': 'WR_APP_SUBTYPE', 'DIVERSION_IN_DELTA': 'POLY_DELTA_ACP'}
LIST_SOURCE_COLUMNS = {'POLY_COUNTY': 'POLY_COUNTY', 'POLY_HUC8': 'POLY_HUC8', 'POLY_BASIN_NAME': 'POLY_BASIN_NAME', 'POLY_WATERSHED_NAME': 'POLY_WATERSHED_NAME'}
LAT_COL = 'POLY_LATITUDE'
LON_COL = 'POLY_LONGITUDE'
REMOVED_PROXY_FEATURES = ['DIVERSION_IN_FASS', 'DIVERSION_IN_WILDANDSCENIC', 'POLY_SOURCE']
TERMINAL = {'Approved', 'Cancelled', 'Rejected'}
EXCLUDED = {'Active', 'Submitted - Pending Acceptance'}
STATUS_EXPECTED = {'Approved': 22263, 'Cancelled': 1015, 'Rejected': 484, 'Active': 772, 'Submitted - Pending Acceptance': 19}
SPLIT_DEFS = {'train': ('1990-01-01', '2001-01-01', 2973, 464), 'eval': ('2001-01-01', '2011-01-01', 623, 198), 'holdout': ('2011-01-01', '2016-01-01', 630, 203)}
TOTAL_ROWS_EXPECTED = 109564
DISTINCT_APPS_EXPECTED = 24553
COHORT_EXPECTED = 4226
POSITIVES_EXPECTED = 865
BASE_REQUIRED = [ID, TIME, 'APP_STATUS'] + list(APP_SOURCE_COLUMNS.values()) + list(LIST_SOURCE_COLUMNS.values()) + [LAT_COL, LON_COL]

def _trunc(text):
    return str(text)[:4000]

def _fail(message):
    raise AssertionError(_trunc(message))

def _add_check(checks, name, observed, expected, passed, detail='', kind=None):
    record = {'check': name, 'observed': _trunc(observed), 'expected': expected, 'passed': bool(passed)}
    if kind is not None:
        record['kind'] = kind
    checks.append(record)
    if not passed:
        suffix = '' if detail == '' else '; ' + str(detail)
        _fail(name + ' failed; observed ' + _trunc(observed) + '; expected ' + str(expected) + suffix)

def _parse_header(line):
    clean = line.lstrip(chr(0xFEFF)).rstrip(chr(13) + chr(10))
    rows = list(csv.reader([clean]))
    return rows[0] if rows else []

def _select_member(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            names = [n for n in zf.namelist() if not n.endswith('/')]
            candidates = []
            for name in names:
                try:
                    with zf.open(name) as fh:
                        head = fh.read(65536).decode('utf-8-sig', errors='replace')
                except Exception:
                    continue
                lines = head.splitlines()
                first = lines[0] if lines else ''
                header = _parse_header(first)
                if ID in header and ('GR_NAME' in header or 'POLY_COUNTY' in header):
                    score = 0
                    if 'APP_STATUS' in header:
                        score += 2
                    if 'POLY_COUNTY' in header:
                        score += 2
                    if 'GR_NAME' in header:
                        score += 1
                    if name.lower().endswith('.csv'):
                        score += 1
                    candidates.append((score, len(head), name, header))
            if not candidates:
                _fail('No archive member had a header containing the application key and geospatial fields; members ' + _trunc(names))
            candidates.sort(key=lambda item: (-item[0], -item[1], item[2]))
            selected = candidates[0]
            return selected[2], selected[3]
    with open(path, 'r', encoding='utf-8-sig', newline='') as fh:
        head = fh.read(65536)
    lines = head.splitlines()
    first = lines[0] if lines else ''
    return None, _parse_header(first)

def _join_unique(series):
    values = sorted({str(value).strip() for value in series.tolist() if str(value).strip() != ''})
    return '|'.join(values)

def _zero_coord(text):
    try:
        return float(text) == 0.0
    except Exception:
        return False

def _coord_first_nonempty(series):
    for value in series.tolist():
        text = str(value).strip()
        if text == '':
            continue
        if _zero_coord(text):
            continue
        return text
    return ''

def build(output, cache):
    output = Path(output)
    cache = Path(cache)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'public').mkdir(parents=True, exist_ok=True)
    (output / 'private').mkdir(parents=True, exist_ok=True)
    checks = []
    local = Path(fetch(URL, cache, 'calwatrs-geospatial.zip'))
    member, header = _select_member(local)
    required = list(dict.fromkeys(BASE_REQUIRED))
    missing = [name for name in required if name not in header]
    observed_header = 'selected archive member ' + str(member) + '; observed headers ' + _trunc(header)
    _add_check(checks, 'source_fields_present', observed_header, 'application key, filing date, lifecycle status, claim and mapped location fields used by the task', len(missing) == 0, 'missing names ' + str(missing))
    _add_check(checks, 'removed_proxy_fields_absent', 'shipped features ' + str(FEATURES), 'no DIVERSION_IN_FASS, DIVERSION_IN_WILDANDSCENIC, or POLY_SOURCE', not any(name in FEATURES for name in REMOVED_PROXY_FEATURES))
    usecols = list(dict.fromkeys(required))
    zf = None
    if member is None:
        handle = open(local, 'r', encoding='utf-8-sig', newline='')
    else:
        zf = zipfile.ZipFile(local)
        handle = io.TextIOWrapper(zf.open(member), encoding='utf-8-sig', newline='')
    frames = []
    all_ids = set()
    status_by_app = {}
    claim_type_values = set()
    subtype_values = set()
    total_rows = 0
    invalid_dates = 0
    out_of_window = 0
    try:
        reader = pd.read_csv(handle, dtype=str, keep_default_na=False, na_filter=False, usecols=usecols, chunksize=25000)
        for chunk in reader:
            total_rows += len(chunk)
            chunk[ID] = chunk[ID].astype(str).str.strip()
            chunk['APP_STATUS'] = chunk['APP_STATUS'].astype(str).str.strip()
            for value in chunk['WR_APP_CLAIM_TYPE'].astype(str).str.strip().tolist():
                if value != '':
                    claim_type_values.add(value)
            for value in chunk['WR_APP_SUBTYPE'].astype(str).str.strip().tolist():
                if value != '':
                    subtype_values.add(value)
            raw_dates = chunk[TIME].astype(str).str.strip()
            parsed = pd.to_datetime(raw_dates, errors='coerce', utc=True)
            dates = parsed.dt.tz_convert(None).dt.normalize()
            valid = dates.notna()
            in_window = valid & (dates >= pd.Timestamp('1990-01-01')) & (dates < pd.Timestamp('2016-01-01'))
            invalid_dates += int((~valid).sum())
            out_of_window += int((valid & ~in_window).sum())
            nonempty = chunk[ID] != ''
            if nonempty.any():
                ids = chunk.loc[nonempty, ID]
                all_ids.update(ids.tolist())
                for app_id, status in zip(ids.tolist(), chunk.loc[nonempty, 'APP_STATUS'].tolist()):
                    status_by_app.setdefault(app_id, set()).add(status)
            keep = nonempty & in_window
            if keep.any():
                part = chunk.loc[keep].copy()
                part['_date'] = dates.loc[keep]
                frames.append(part)
    finally:
        handle.close()
        if zf is not None:
            zf.close()
    _add_check(checks, 'source_relationship_rows', total_rows, TOTAL_ROWS_EXPECTED, total_rows == TOTAL_ROWS_EXPECTED)
    _add_check(checks, 'source_distinct_applications', len(all_ids), DISTINCT_APPS_EXPECTED, len(all_ids) == DISTINCT_APPS_EXPECTED)
    claim_examples = ['Riparian', 'Registration']
    folded_claim = {value.casefold() for value in claim_type_values}
    observed_claim_examples = [value for value in claim_examples if value.casefold() in folded_claim]
    _add_check(checks, 'claim_type_source_examples', 'matched examples ' + str(observed_claim_examples), 'at least one published WR_APP_CLAIM_TYPE example appears', len(observed_claim_examples) > 0)
    subtype_examples = ['Registration Domestic', 'Stockpond']
    folded_subtype = {value.casefold() for value in subtype_values}
    observed_subtype_examples = [value for value in subtype_examples if value.casefold() in folded_subtype]
    _add_check(checks, 'subtype_source_examples', 'matched examples ' + str(observed_subtype_examples), 'at least one published WR_APP_SUBTYPE example appears', len(observed_subtype_examples) > 0)
    conflicts = {app_id: sorted(values) for app_id, values in status_by_app.items() if len(values) > 1}
    _add_check(checks, 'status_one_per_application', 'conflicting applications ' + str(len(conflicts)), 'one lifecycle status per application', len(conflicts) == 0, 'selected archive member ' + str(member) + '; observed headers ' + _trunc(header))
    app_status = {app_id: next(iter(values)) for app_id, values in status_by_app.items()}
    status_counts = Counter(app_status.values())
    _add_check(checks, 'status_inventory', str(dict(status_counts)), str(STATUS_EXPECTED), dict(status_counts) == STATUS_EXPECTED)
    if not frames:
        _fail('No rows survived the application-key and date-window checks; selected archive member ' + str(member) + '; observed headers ' + _trunc(header))
    df = pd.concat(frames, ignore_index=True)
    in_window_ids = set(df[ID])
    _add_check(checks, 'in_window_rows_present', 'in-window rows ' + str(len(df)) + '; invalid dates ' + str(invalid_dates) + '; outside-window dates ' + str(out_of_window), 'at least one valid in-window row; invalid and outside-window dates are excluded, never labeled', len(df) > 0)
    in_window_status = Counter(app_status.get(app_id, '') for app_id in in_window_ids)
    _add_check(checks, 'in_window_status_mix', str(dict(in_window_status)), 'terminal statuses retained; Active and Submitted - Pending Acceptance excluded; unknown statuses not labeled', all(value in TERMINAL or value in EXCLUDED for value in in_window_status), 'selected archive member ' + str(member))
    terminal_ids = {app_id for app_id in in_window_ids if app_status.get(app_id) in TERMINAL}
    df = df[df[ID].isin(terminal_ids)].copy()
    cohort_ids = set(df[ID])
    _add_check(checks, 'terminal_cohort_applications', len(cohort_ids), COHORT_EXPECTED, len(cohort_ids) == COHORT_EXPECTED)
    date_counts = df.groupby(ID, sort=False)['_date'].nunique()
    bad_dates = date_counts[date_counts > 1]
    _add_check(checks, 'one_filing_date_per_application', 'conflicting applications ' + str(len(bad_dates)), 'one APP_APPLIED_DATE per application', len(bad_dates) == 0, 'selected archive member ' + str(member) + '; observed headers ' + _trunc(header))
    grouped = df.groupby(ID, sort=False)
    app = grouped.size().reset_index(name='_n')
    app = app[[ID]]
    app['_date'] = app[ID].map(grouped['_date'].first())
    app['APP_STATUS'] = app[ID].map(grouped['APP_STATUS'].first())
    for out_col, src_col in list(APP_SOURCE_COLUMNS.items()) + list(LIST_SOURCE_COLUMNS.items()):
        aggregated = grouped[src_col].agg(_join_unique)
        app[out_col] = app[ID].map(aggregated)
    app[LAT_COL] = app[ID].map(grouped[LAT_COL].agg(_coord_first_nonempty))
    app[LON_COL] = app[ID].map(grouped[LON_COL].agg(_coord_first_nonempty))
    app[TARGET] = app['APP_STATUS'].map(lambda status: 1 if status in ('Cancelled', 'Rejected') else 0 if status == 'Approved' else None)
    if app[TARGET].isna().any():
        _fail('Unexpected non-terminal status in terminal cohort; counts ' + str(app['APP_STATUS'].value_counts().to_dict()))
    app[TARGET] = app[TARGET].astype(int)
    app[TIME] = app['_date'].dt.strftime('%Y-%m-%d')
    bad_format = ~app[TIME].astype(str).str.match(r'^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
    _add_check(checks, 'time_column_iso_date', 'bad values ' + str(int(bad_format.sum())), 'YYYY-MM-DD calendar dates', int(bad_format.sum()) == 0)
    for feature in FEATURES:
        nonempty = int((app[feature].astype(str).str.strip() != '').sum())
        _add_check(checks, 'feature_nonempty_' + feature, 'nonempty rows ' + str(nonempty) + ' of ' + str(len(app)), 'at least one nonempty value; missing remains empty and is not zero', nonempty > 0)
    for column in (LAT_COL, LON_COL):
        text = app[column].astype(str).str.strip()
        numbers = pd.to_numeric(text.replace('', np.nan), errors='coerce')
        zero_count = int((numbers == 0).sum())
        _add_check(checks, 'coordinate_zero_sentinel_removed_' + column, 'selected zero values ' + str(zero_count), 'no selected coordinate equals the publisher missing sentinel zero', zero_count == 0)
    app = app[OUT_COLUMNS].sort_values([TIME, ID], kind='mergesort').reset_index(drop=True)
    duplicate_count = int(app[ID].duplicated().sum())
    _add_check(checks, 'duplicate_application_ids', duplicate_count, 0, duplicate_count == 0, 'selected archive member ' + str(member))
    target_values = sorted(app[TARGET].unique().tolist())
    _add_check(checks, 'target_binary', str(target_values), '[0, 1]', target_values == [0, 1])
    _add_check(checks, 'constructed_application_count', len(app), COHORT_EXPECTED, len(app) == COHORT_EXPECTED)
    _add_check(checks, 'total_positives', int(app[TARGET].sum()), POSITIVES_EXPECTED, int(app[TARGET].sum()) == POSITIVES_EXPECTED)
    for column, lower, upper in [(LAT_COL, -90.0, 90.0), (LON_COL, -180.0, 180.0)]:
        values = app[column].astype(str).str.strip()
        nonempty = values != ''
        numbers = pd.to_numeric(values.where(nonempty, np.nan), errors='coerce')
        unparseable = nonempty & numbers.isna()
        out_of_range = nonempty & ((numbers < lower) | (numbers > upper))
        observed = 'nonempty ' + str(int(nonempty.sum())) + '; min ' + str(numbers.min()) + '; max ' + str(numbers.max()) + '; unparseable ' + str(int(unparseable.sum())) + '; out_of_range ' + str(int(out_of_range.sum()))
        passed = (int(nonempty.sum()) > 0) and (int(unparseable.sum()) == 0) and (int(out_of_range.sum()) == 0)
        _add_check(checks, 'unit_range_' + column, observed, 'decimal degrees within [' + str(lower) + ', ' + str(upper) + ']', passed, kind='unit')
    splits = {}
    for split_name, definition in SPLIT_DEFS.items():
        start, end, expected_count, expected_positives = definition
        if start is None:
            mask = app[TIME] < end
        elif end is None:
            mask = app[TIME] >= start
        else:
            mask = (app[TIME] >= start) & (app[TIME] < end)
        frame = app.loc[mask].copy()
        count = len(frame)
        positives = int(frame[TARGET].sum()) if count > 0 else 0
        _add_check(checks, 'split_' + split_name + '_applications', count, expected_count, count == expected_count)
        _add_check(checks, 'split_' + split_name + '_positives', positives, expected_positives, positives == expected_positives)
        values = sorted(frame[TARGET].unique().tolist()) if count > 0 else []
        _add_check(checks, 'split_' + split_name + '_binary_target', str(values), '[0, 1]', count > 0 and set(values) <= {0, 1})
        _add_check(checks, 'split_' + split_name + '_columns', str(list(frame.columns)), str(OUT_COLUMNS), list(frame.columns) == OUT_COLUMNS)
        splits[split_name] = frame
    total_split_rows = sum(len(frame) for frame in splits.values())
    _add_check(checks, 'split_rows_partition_applications', total_split_rows, len(app), total_split_rows == len(app))
    splits['train'].to_csv(output / 'public' / 'train.csv', index=False)
    splits['eval'].to_csv(output / 'public' / 'eval.csv', index=False)
    splits['holdout'].to_csv(output / 'private' / 'holdout.csv', index=False)
    return checks
