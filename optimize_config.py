import json
import glob
import importlib.util
from itertools import product


def load_module_from(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def collect_matches(backtest):
    rows = []
    for path in sorted(glob.glob('worldcup_data/*.txt')):
        for m in backtest.parse_txt_file(path):
            rows.append(m)
    return rows


def evaluate(rows, predmod, rules):
    correct = 0
    total = 0
    for m in rows:
        div = predmod.calculate_divination(m['year'], m['month'], m['day'], m['hour'], m['minute'])
        h, a = map(int, m['score'].split('-'))
        real = 'HOME_WIN' if h > a else ('AWAY_WIN' if h < a else 'DRAW')
        total += 1
        # prediction rule
        ts_away = rules['away_score_threshold']
        tw_warn = rules['draw_warn_threshold']
        ts_draw = rules['draw_score_threshold']
        th_home = rules['home_score_threshold']

        if div['total_score'] <= ts_away:
            pred = 'AWAY_WIN'
        elif div['warn_count'] >= tw_warn and div['total_score'] <= ts_draw:
            pred = 'DRAW'
        elif div['total_score'] >= th_home:
            pred = 'HOME_WIN'
        else:
            pred = 'HOME_WIN'

        if pred == real:
            correct += 1

    return correct / total if total else 0.0


def main():
    backtest = load_module_from('backtest_v2.0.py', 'backtest')
    predmod = load_module_from('predict_v06.py', 'predmod')

    print('Collecting matches...')
    rows = collect_matches(backtest)
    print('Matches:', len(rows))

    # grid
    away_range = range(-8, -2)  # -8..-3
    draw_warn_range = [1, 2, 3]
    draw_score_range = range(-5, 1)  # -5..0
    home_range = range(2, 6)  # 2..5

    best = (0.0, None)
    tested = 0
    top = []
    for away_thr, draw_warn, draw_score, home_thr in product(away_range, draw_warn_range, draw_score_range, home_range):
        rules = {
            'away_score_threshold': away_thr,
            'draw_warn_threshold': draw_warn,
            'draw_score_threshold': draw_score,
            'home_score_threshold': home_thr,
        }
        acc = evaluate(rows, predmod, rules)
        tested += 1
        if acc > best[0]:
            best = (acc, rules)
        top.append((acc, rules))

    top_sorted = sorted(top, key=lambda x: x[0], reverse=True)[:10]
    print('Tested', tested, 'configs. Best:')
    print(best)

    result_path = 'prediction_config.best.json'
    out = {
        'rules': best[1],
        'probs': {
            'away': {"HOME_WIN": 0.1, "DRAW": 0.2, "AWAY_WIN": 0.7},
            'draw': {"HOME_WIN": 0.15, "DRAW": 0.7, "AWAY_WIN": 0.15},
            'home': {"HOME_WIN": 0.75, "DRAW": 0.2, "AWAY_WIN": 0.05},
            'default': {"HOME_WIN": 0.6, "DRAW": 0.25, "AWAY_WIN": 0.15}
        }
    }
    with open(result_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    # also overwrite main config
    with open('prediction_config.json', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print('Top 10 configs:')
    for acc, rules in top_sorted:
        print(f'acc={acc:.4f} rules={rules}')


if __name__ == '__main__':
    main()
