import os
import re
import json
import hashlib
import pandas as pd
from datetime import datetime
# 确保 predict_v06.py 和此脚本在同一目录下
from predict_v06 import calculate_divination, get_prediction, get_prediction_result

# ==================== 1. 核心配置 ====================
DATA_DIR = "./worldcup_data"  # 你的所有txt文件都放在这里
OUTPUT_CSV = "backtest_result_v2.0.csv"

# ==================== 2. 升级版：解析本地 TXT 文件（带精确时间） ====================
def parse_txt_file(file_path):
    """
    专为历史世界杯数据定制的解析器。
    能从文本中提取日期、当地时间、时区，并转换为北京时间。
    """
    matches = []
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 从文件名中提取年份，例如 "1930.txt" -> 1930
    year = 1930
    filename = os.path.basename(file_path)
    year_match = re.search(r'(19|20)\d{2}', filename)
    if year_match:
        year = int(year_match.group())

    date_header_pattern = re.compile(
        r'^(?:[A-Za-z]{3}\s+)?(?P<month>[A-Za-z]{3})\s+(?P<day>\d{1,2})(?:\s+(?P<time>\d{1,2}:\d{2}))?\s+(?P<tz>UTC[+-]\d+)' 
        r'(?:\s+@.*)?$'
    )
    inline_match_pattern = re.compile(
        r'(?P<time>\d{1,2}:\d{2})\s+(?P<tz>UTC[+-]\d+)\s+(?P<home>.+?)\s+(?P<score>\d{1,2}-\d{1,2})(?:\s+[A-Za-z.()]+)*\s+(?P<away>.+?)\s+@'
    )
    team_score_pattern = re.compile(
        r'^(?P<home>.+?)\s+v(?:s)?\s+(?P<away>.+?)\s+(?P<score>\d{1,2}-\d{1,2})$'
    )

    current_month = None
    current_day = None
    pending_dt = None
    seen = set()

    def convert_to_beijing(year_val, month_val, day_val, hour_local, minute_local, tz_offset):
        from datetime import timedelta
        dt = datetime(year_val, month_val, day_val, hour_local, minute_local)
        dt_bj = dt + timedelta(hours=(8 - tz_offset))
        return dt_bj

    def build_match(year_val, month_str, day_val, time_str, tz_str, home_team, away_team, score_str):
        hour_local, minute_local = map(int, time_str.split(':'))
        tz_offset = int(tz_str.replace('UTC', ''))
        dt_bj = convert_to_beijing(year_val, datetime.strptime(month_str, "%b").month, day_val, hour_local, minute_local, tz_offset)
        key = (dt_bj.year, dt_bj.month, dt_bj.day, dt_bj.hour, dt_bj.minute, home_team, away_team, score_str)
        if key in seen:
            return None
        seen.add(key)
        return {
            'year': dt_bj.year,
            'month': dt_bj.month,
            'day': dt_bj.day,
            'hour': dt_bj.hour,
            'minute': dt_bj.minute,
            'home_team': home_team,
            'away_team': away_team,
            'score': score_str
        }

    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        date_match = date_header_pattern.match(stripped)
        if date_match:
            current_month = date_match.group('month')
            current_day = int(date_match.group('day'))
            pending_dt = {
                'month': current_month,
                'day': current_day,
                'time': date_match.group('time'),
                'tz': date_match.group('tz')
            }
            inline_match = inline_match_pattern.search(stripped)
            if inline_match:
                result = build_match(
                    year, current_month, current_day,
                    inline_match.group('time'), inline_match.group('tz'),
                    inline_match.group('home').strip(), inline_match.group('away').strip(),
                    inline_match.group('score')
                )
                if result:
                    matches.append(result)
                pending_dt = None
            continue

        inline_match = inline_match_pattern.search(stripped)
        if inline_match:
            if not current_month or not current_day:
                continue
            result = build_match(
                year, current_month, current_day,
                inline_match.group('time'), inline_match.group('tz'),
                inline_match.group('home').strip(), inline_match.group('away').strip(),
                inline_match.group('score')
            )
            if result:
                matches.append(result)
            pending_dt = None
            continue

        team_match = team_score_pattern.match(stripped)
        if team_match and pending_dt and pending_dt.get('time') and pending_dt.get('tz'):
            result = build_match(
                year, pending_dt['month'], pending_dt['day'],
                pending_dt['time'], pending_dt['tz'],
                team_match.group('home').strip(), team_match.group('away').strip(),
                team_match.group('score')
            )
            if result:
                matches.append(result)
            pending_dt = None
            continue

    return matches

    return matches

# ==================== 3. 真正的回测引擎 ====================
def run_real_backtest():
    all_results = []
    total, correct = 0, 0
    # load prediction config (if any) to annotate outputs
    cfg = {}
    cfg_id = ''
    cfg_summary = ''
    try:
        with open('prediction_config.json', 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        s = json.dumps(cfg.get('rules', cfg), sort_keys=True, ensure_ascii=False)
        cfg_id = hashlib.sha1(s.encode('utf-8')).hexdigest()[:10]
        cfg_summary = ','.join(f"{k}={v}" for k, v in sorted(cfg.get('rules', {}).items()))
    except Exception:
        cfg = {}
        cfg_id = ''
        cfg_summary = ''
    
    # 遍历文件夹里的所有txt文件
    if not os.path.exists(DATA_DIR):
        print(f"❌ 错误：找不到数据文件夹 '{DATA_DIR}'，请确保它和脚本在同一目录下。")
        return

    txt_files = [f for f in os.listdir(DATA_DIR) if f.endswith(".txt")]
    if not txt_files:
        print(f"❌ 错误：在 '{DATA_DIR}' 文件夹里没有找到任何 .txt 文件。")
        return

    for filename in txt_files:
        path = os.path.join(DATA_DIR, filename)
        print(f"📂 正在处理文件: {filename}...")
        file_matches = parse_txt_file(path)
        
        for m in file_matches:
            total += 1
            
            # 调用 v0.6 核心算法进行起卦
            div_result = calculate_divination(m['year'], m['month'], m['day'], m['hour'], m['minute'])
            prediction = get_prediction_result(div_result['warn_count'], div_result['total_score'])
            prediction_text = prediction.get('text', '')
            probs = prediction.get('probs', None)
            if probs:
                # choose predicted outcome by highest probability
                predicted_outcome = max(probs.items(), key=lambda x: x[1])[0]
            else:
                predicted_outcome = prediction.get('outcome', 'UNKNOWN')
            
            # 解析真实比赛结果
            h_score, a_score = map(int, m['score'].split('-'))
            if h_score > a_score:
                real_result = 'HOME_WIN'
            elif h_score < a_score:
                real_result = 'AWAY_WIN'
            else:
                real_result = 'DRAW'
            
            is_correct = (predicted_outcome == real_result)
            if is_correct:
                correct += 1
            
            all_results.append({
                'Date': f"{m['year']}-{m['month']}-{m['day']}",
                'Match': f"{m['home_team']} vs {m['away_team']}",
                'Score': m['score'],
                'Real_Result': real_result,
                'Hexagram': div_result['main_hex'],
                'Total_Score': div_result['total_score'],
                'Prediction_Text': prediction_text,
                'Predicted': predicted_outcome,
                'Result': '✅' if is_correct else '❌',
                'Config_ID': cfg_id,
                'Config_Summary': cfg_summary
            })
            
    # 保存并输出报告
    if all_results:
        df = pd.DataFrame(all_results)
        df.to_csv(OUTPUT_CSV, index=False, encoding='utf-8-sig')
        # also write annotated copy for convenience
        try:
            annotated = OUTPUT_CSV.replace('.csv', '.annotated.csv')
            df.to_csv(annotated, index=False, encoding='utf-8-sig')
        except Exception:
            pass
        
        accuracy = (correct / total * 100) if total > 0 else 0
        print("\n" + "="*50)
        print(f"🏁 v2.0 真实时间回测完成！共处理 {total} 场比赛")
        print(f"📊 预测准确场次: {correct} / {total}")
        print(f"📈 真实准确率: {accuracy:.2f}%")
        print(f"💾 详细报告已保存至: {OUTPUT_CSV}")
        if cfg_id:
            print(f"🔖 使用配置 ID: {cfg_id}  摘要: {cfg_summary}")
        print("="*50)
    else:
        print("❌ 未解析到任何比赛数据，请检查txt文件格式。")

if __name__ == "__main__":
    run_real_backtest()