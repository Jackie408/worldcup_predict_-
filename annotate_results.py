import json
import hashlib
from datetime import datetime
import pandas as pd
import os


def load_config(path='prediction_config.json'):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def make_config_id(conf):
    s = json.dumps(conf.get('rules', conf), sort_keys=True, ensure_ascii=False)
    h = hashlib.sha1(s.encode('utf-8')).hexdigest()
    return h[:10]


def summarize_rules(rules):
    return ','.join(f"{k}={v}" for k, v in sorted(rules.items()))


def main():
    cfg = load_config()
    cfg_id = make_config_id(cfg)
    cfg_summary = summarize_rules(cfg.get('rules', {}))

    src = 'backtest_result_v2.0.csv'
    if not os.path.exists(src):
        print('Missing', src)
        return

    df = pd.read_csv(src)
    df['Config_ID'] = cfg_id
    df['Config_Summary'] = cfg_summary
    out = 'backtest_result_v2.0.annotated.csv'
    df.to_csv(out, index=False)
    print('Wrote', out, 'rows=', len(df))
    print('Config_ID', cfg_id)


if __name__ == '__main__':
    main()
