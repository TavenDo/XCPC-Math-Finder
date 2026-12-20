import tkinter as tk
from tkinter import ttk, messagebox
import json
import os
import datetime
from contest_catalog import CATALOG, lookup_sources, read, source_id, write
from problem_catalog import enrich_problem, duplicate_problem, split_tags, validate_url

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FILE_PATH = os.path.join(BASE_DIR, "math_problems.json")
WORK_FILE_PATH = os.path.join(BASE_DIR, "Math_work.json")

CATEGORIES = ["计数问题", "纯数论", "线性代数", "概率与期望", "Ad-hoc","每日一题"]
DIFFICULTIES = ["Template", "Easy", "Medium", "Hard"]
PLATFORMS = ["Codeforces", "QOJ", "Luogu","Nowcoder"]

def load_data(filepath):
    if not os.path.exists(filepath):
        return []
    data = read(filepath)
    if not isinstance(data, list):
        raise ValueError(f"题库格式错误: {filepath}")
    return data

def save_data(filepath, data):
    try:
        write(filepath, data)
        return True
    except Exception as e:
        messagebox.showerror("写入失败", f"无法保存文件 ({filepath}): {e}")
        return False

class MathProblemApp:
    def __init__(self, root):
        self.root = root
        self.root.title("XCPC Math Finder 录入工具")
        self.root.geometry("600x820")
        self.root.resizable(False, False)

        frame = ttk.Frame(root, padding="20 20 20 20")
        frame.pack(fill=tk.BOTH, expand=True)

        self.var_platform = tk.StringVar(value="Codeforces")
        self.var_contest_name = tk.StringVar()
        self.var_contest_url = tk.StringVar()
        self.var_problem_id = tk.StringVar()
        self.var_category = tk.StringVar()
        self.var_subcategory = tk.StringVar()
        self.var_difficulty = tk.StringVar()
        self.var_title = tk.StringVar()
        self.var_problem_url = tk.StringVar()
        self.var_knowledge = tk.StringVar()
        self.var_algorithms = tk.StringVar()
        self.var_thinking_tags = tk.StringVar()
        self.var_recommendation = tk.StringVar()
        self.var_collection_status = tk.StringVar(value="approved")

        self._build_ui(frame)

    def _build_ui(self, parent):
        row = 0
        
        ttk.Label(parent, text="平    台:").grid(row=row, column=0, sticky=tk.W, pady=4)
        cb_platform = ttk.Combobox(parent, textvariable=self.var_platform, values=PLATFORMS, state="readonly", width=44)
        cb_platform.grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        ttk.Label(parent, text="比赛名称:").grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.var_contest_name, width=46).grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        ttk.Label(parent, text="比赛链接:").grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.var_contest_url, width=46).grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        ttk.Label(parent, text="题    号:").grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.var_problem_id, width=46).grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        ttk.Label(parent, text="题目大类:").grid(row=row, column=0, sticky=tk.W, pady=4)
        cb_category = ttk.Combobox(parent, textvariable=self.var_category, values=CATEGORIES, state="readonly", width=44)
        cb_category.grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        ttk.Label(parent, text="细分小类:").grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Entry(parent, textvariable=self.var_subcategory, width=46).grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        ttk.Label(parent, text="难    度:").grid(row=row, column=0, sticky=tk.W, pady=4)
        cb_diff = ttk.Combobox(parent, textvariable=self.var_difficulty, values=DIFFICULTIES, state="readonly", width=44)
        cb_diff.grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        for label, var in [
            ("题目名称（选填）:", self.var_title),
            ("题目链接（选填）:", self.var_problem_url),
            ("知识点（逗号分隔）:", self.var_knowledge),
            ("算法工具（逗号分隔）:", self.var_algorithms),
            ("思维标签（逗号分隔）:", self.var_thinking_tags),
        ]:
            ttk.Label(parent, text=label).grid(row=row, column=0, sticky=tk.W, pady=4)
            ttk.Entry(parent, textvariable=var, width=46).grid(row=row, column=1, sticky=tk.W, pady=4)
            row += 1
        ttk.Label(parent, text="推荐度（选填）:").grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Combobox(parent, textvariable=self.var_recommendation, values=["", "1", "2", "3", "4", "5"], state="readonly", width=44).grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1
        ttk.Label(parent, text="收录状态:").grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Combobox(parent, textvariable=self.var_collection_status, values=["approved", "candidate", "archived"], state="readonly", width=44).grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        # 思维路径输入区（多行文本框）
        ttk.Label(parent, text="思维路径:").grid(row=row, column=0, sticky=tk.NW, pady=4)
        self.txt_thinking = tk.Text(parent, width=46, height=4, font=("Segoe UI", 9))
        self.txt_thinking.grid(row=row, column=1, sticky=tk.W, pady=4)
        row += 1

        ttk.Separator(parent, orient=tk.HORIZONTAL).grid(row=row, column=0, columnspan=2, sticky="ew", pady=12)
        row += 1

        btn_save = ttk.Button(parent, text="保存至题库", command=self.save_entry, width=20)
        btn_save.grid(row=row, column=0, columnspan=2, pady=8)

    def save_entry(self):
        platform = self.var_platform.get().strip()
        c_name = self.var_contest_name.get().strip()
        c_url = self.var_contest_url.get().strip()
        p_id = self.var_problem_id.get().strip().upper()
        category = self.var_category.get().strip()
        subcat = self.var_subcategory.get().strip()
        diff = self.var_difficulty.get().strip()
        thinking = self.txt_thinking.get("1.0", tk.END).strip()

        if not all([platform, c_name, c_url, p_id, category, subcat, diff]):
            messagebox.showwarning("校验失败", "除思维路径外，其余基本字段均为必填项！")
            return

        if not validate_url(c_url):
            messagebox.showwarning("校验失败", "比赛链接必须是有效的 HTTP(S) URL")
            return
        try:
            raw_contest_id = c_url.split('?')[0].rstrip('/').split('/')[-1]
            unique_id = f"{platform}_{raw_contest_id}_{p_id}"
        except Exception:
            unique_id = f"{platform}_{int(datetime.datetime.now().timestamp())}_{p_id}"

        try:
            problems_data = load_data(FILE_PATH)
            work_data = load_data(WORK_FILE_PATH) if thinking else []
        except Exception as e:
            messagebox.showerror("读取失败", str(e))
            return

        new_problem = {
            "id": unique_id,
            "platform": platform,
            "contest_name": c_name,
            "contest_url": c_url,
            "problem_id": p_id,
            "category": category,
            "subcategory": subcat,
            "difficulty": diff,
            "status": False 
        }

        try:
            contest = lookup_sources(read(CATALOG)).get(source_id(platform, c_url))
        except Exception as e:
            messagebox.showerror('比赛库读取失败', str(e))
            return
        new_problem.update(contest_id=contest['id'] if contest else None,
                           collection_status=self.var_collection_status.get())
        try:
            explicit_tags = {
                "knowledge": split_tags(self.var_knowledge.get()),
                "algorithms": split_tags(self.var_algorithms.get()),
                "thinking": split_tags(self.var_thinking_tags.get()),
            }
            new_problem = enrich_problem(
                new_problem, new=True, extra_tags=explicit_tags,
                title=self.var_title.get(), problem_url=self.var_problem_url.get().strip(),
                recommendation=int(self.var_recommendation.get()) if self.var_recommendation.get() else None
            )
            duplicate = duplicate_problem(problems_data, new_problem)
        except (ValueError, KeyError) as e:
            messagebox.showerror("校验失败", str(e))
            return
        if duplicate:
            messagebox.showerror("重复错误", f"该平台的题目已存在：{duplicate['id']}")
            return
        problems_data.append(new_problem)
        if not save_data(FILE_PATH, problems_data):
            return

        # 若填写了思维路径，更新/追加到 Math_work.json
        if thinking:
            matched = False
            for item in work_data:
                if item.get("id") == unique_id:
                    item["thinking"] = thinking
                    matched = True
                    break
            if not matched:
                work_data.append({
                    "id": unique_id,
                    "thinking": thinking
                })
            if not save_data(WORK_FILE_PATH, work_data):
                messagebox.showwarning('部分保存成功', '题目已保存，但思维路径未写入。请先备份当前输入。')
                return

        messagebox.showinfo("录入成功", f"题目 {p_id} 已成功保存！\n思维路径状态: {'已记录' if thinking else '未填写'}")
        self.var_problem_id.set("")
        self.var_subcategory.set("")
        self.var_difficulty.set("")
        for var in (self.var_title, self.var_problem_url, self.var_knowledge, self.var_algorithms,
                    self.var_thinking_tags, self.var_recommendation):
            var.set("")
        self.txt_thinking.delete("1.0", tk.END)

if __name__ == "__main__":
    root = tk.Tk()
    style = ttk.Style()
    if "vista" in style.theme_names():
        style.theme_use("vista")
    elif "clam" in style.theme_names():
        style.theme_use("clam")
    app = MathProblemApp(root)
    root.mainloop()