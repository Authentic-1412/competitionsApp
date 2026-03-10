import os
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from app.database.supabase_client import supabase
from supabase import create_client

# 加载.env 文件中的url和 key
import os
from pathlib import Path
from dotenv import load_dotenv
# ai规划
import openai
import json
# 用户数据入库
from pydantic import BaseModel, Field
from typing import Optional

# 假设你已经写好了这些模块
# from app.database.supabase_client import supabase
# from app.crawler.engine import run_ocr_pipeline

base_dir = Path(__file__).resolve().parent.parent
env_path = base_dir / ".env"
load_dotenv(dotenv_path=env_path)
print(f"Loading env from: {env_path}")
sup_api_key = os.getenv("sup_KEY")
sup_api_url = os.getenv("sup_URL")
supabase = create_client(sup_api_url, sup_api_key)

app = FastAPI(title="Pearl 竞赛助手全能后端")

# --- 1. 基础配置：解决跨域问题 (CORS) ---
# 逻辑：允许前端（如 Flutter 或 React）跨域访问后端 API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 2. 数据模型 (Schemas) ---
class PostCreate(BaseModel):
    title: str
    content: str
    comp_id: Optional[int] = None



# --- 3. 竞赛与倒计时模块 ---
@app.get("/competitions")
async def get_all_competitions():
    """
    逻辑：从 Supabase 读取数据并返回。
    前端拿到后，根据 com_begin 和 sign_up_end 在本地算倒计时。
    """
    # res = supabase.table("competitions").select("*").execute()
    # return res.data
    return {"message": "返回竞赛列表及时间戳"}

# 竞赛信息搜索
@app.get("/competitions/search")
async def read_competition_by_name(name: str):
# 上面的name: str参数是FASTAPI接口定义的变量名，存放前端传过来的变量名

    """
    逻辑：根据竞赛名称模糊搜索。
    参数：name 是用户输入的搜索关键词。
    返回：返回id、竞赛名称、竞赛所属类别列表。
    """
    try:
        response = supabase.table("competitions") \
            .select("id", "title","category") \
            .ilike("title", f"%{name}%") \
            .execute()
        
   
        if not response.data:
            content = {"message": f"未找到名称包含 '{name}' 的竞赛",
                       "results": []}
        else:
            content = {"search_keyword": name,
                       "count": len(response.data),
                "results": response.data}
        return JSONResponse(content=content, media_type="application/json; charset=utf-8")
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/competitions/{comp_id}")
async def read_competition_by_id(comp_id: int):
    """
    逻辑：根据竞赛 id 查询详细信息。
    参数：comp_id 是竞赛的唯一标识符。
    返回：返回竞赛的详细信息。
    """
    response = supabase.table("competitions") \
        .select("*") \
        .eq("id", comp_id) \
        .single() \
        .execute()

    if not response.data:
        content = {"message": f"未找到 id 为 '{comp_id}' 的竞赛"}
    else:       
        content = {"results": response.data}
    return JSONResponse(content=content, media_type="application/json; charset=utf-8")



# --- 4. 论坛发布模块 ---
@app.post("/forum/posts")
async def create_post(post: PostCreate):
    """
    逻辑：用户发布帖子。
    参数：post 对象包含标题和内容。
    """
    new_post = {
        "title": post.title,
        "content": post.content,
        "created_at": datetime.now().isoformat()
    }
    # supabase.table("posts").insert(new_post).execute()
    return {"status": "success", "data": new_post}

# AI规划
base_dir = Path(__file__).resolve().parent.parent
env_path = base_dir / ".env"
load_dotenv(dotenv_path=env_path)
print(f"Loading env from: {env_path}")
ai_api_key = os.getenv("AI_KEY")
ai_api_url = os.getenv("AI_URL")
client = openai.OpenAI(api_key=ai_api_key, base_url=ai_api_url)
@app.post("/ai/plan/json")
async def generate_competition_plan(name: str, user_id: str, user_query: str = ""):
    """
    逻辑：调用 AI模型 结合库内竞赛数据生成建议。
    """
    AI_model = "gpt-4o-mini"
    search_pattern = "%" + "%".join(list(name)) + "%"
    # 将“数模”变为“%数%模%”，%表示任意字符，实现AND 关系 + 顺序限制
    
    matches = supabase.table("competitions") \
        .select("*") \
        .ilike("title", search_pattern) \
        .limit(3) \
        .execute()
    user_res = supabase.table("users")\
        .select("name, major, grade, school") \
        .eq("id", user_id) \
        .single() \
        .execute()
        # ，single(): 只返回一条信息，不输出列表
        
        
    if not matches.data:
        # 兜底逻辑：让 AI 根据用户输入的名称凭空给个通用规划（或者报错）
        context_info = f"用户提到的竞赛名称是：{name}，请你联网搜索相关信息"
        display_name = name
    else:
        # 逻辑：取匹配度最高的第一条数据
        display_name = matches.data[0]["title"]
        comp_info = matches.data[0]
        context_info = f"""竞赛全称：{comp_info['title']}
        详情：{comp_info.get('description', 'None')}
        报名费：{comp_info.get('fee', 'None')}
        队伍限制：{comp_info.get('team_limit', 'None')}
        竞赛形式：{comp_info.get('form_type', 'None')}
        竞赛类别：{comp_info.get('category', 'None')}
        官网链接：{comp_info.get('official_url', 'None')}
        """
   
        
    if not user_res.data:
        user_info = {"name": "未知", "major": "未知", "grade": "未知", "school": "未知"}
    else:
        user_info = user_res.data
    prompt = f"""你是一个专业竞赛指导老师，用户想参加{display_name}，该比赛的背景参考信息是{context_info}，用户的信息是：
    - 姓名：{user_info.get('name', '未知')}
    - 专业：{user_info.get('major', '未知')}
    - 年级：{user_info.get('grade', '未知')}
    - 学校：{user_info.get('school', '未知')}
    - 竞赛经验：{user_info.get('remark', '未知')}
    ，请规划竞赛路线。
    你的任务是：
    1. 结合该同学的专业背景和年级水平，制定一份详细的备赛路线图。
    - 如果是低年级：侧重基础技能补齐和组队建议。
    - 如果是高年级：侧重项目实战经验、算法优化和论文精修。
    2. 给出具体的学习资源推荐（如课程、书籍、练习平台等），并说明每个阶段的重点和目标。
    3. 请务必以 JSON 格式返回结果，包含一个 'plan' 列表，每个阶段对象应包含：stage_name(阶段名), duration(耗时), tasks(任务描述列表), resources(该阶段推荐资源)。
    """
    try:
        response = client.chat.completions.create(
                model=AI_model, # Demo 演示建议用 4o 或 Gemini 效果更稳
                messages=[{"role": "system", "content": prompt},
                          {"role": "user", "content": user_query}],
                response_format={"type": "json_object"}
            )
        result = json.loads(response.choices[0].message.content)
        # content = f"""已基于您的{user_info['major']}专业和{user_info['grade']}年级背景定制{display_name}的学习路径：{result}"""

        # 直接构造一个字典
        final_result = {
            "status": "success",
            "message": f"已基于您的 {user_info['major']} 专业信息和 {user_info['grade']} 年级背景定制{display_name}的学习路径",
            "plan_content": result  # 这里的 result 是你 json.loads 后的 AI 结果
        }
    except Exception as e:
        final_result = {
            "status": "error",
            "message": f" AI思考断片了，请重试。错误: {str(e)}"
        }

    supabase.table("ai_plans").insert({
    "user_id": user_id,
    "comp_name": display_name,
    "user_query": user_query,
    "plan_json": result  # 直接把 AI 的字典塞进去，jsonb 会自动处理
    }).execute()
    return final_result
    # 这里调用你之前的 OpenAI 请求逻辑
    # return JSONResponse(content=content, media_type="application/json; charset=utf-8")
    
    
@app.post("/ai/plan")
async def generate_competition_plan(user_id: str, user_query: str):
    """
    逻辑：去掉库内竞赛匹配，直接根据用户 Query 和个人画像生成纯文字规划。
    """
    AI_model = "gpt-4o-mini"
    
    # 1. 获取用户信息（这步依然保留，因为 AI 需要根据专业和年级来定制内容）
    user_res = supabase.table("users")\
        .select("name, major, grade, school, remark") \
        .eq("id", user_id) \
        .single() \
        .execute()
    
    if not user_res.data:
        user_info = {"name": "同学", "major": "通用", "grade": "大学", "school": "未知", "remark": "暂无"}
    else:
        user_info = user_res.data

    # 2. 重新构建 Prompt：去掉库内信息，强化个人画像引导
    system_prompt = f"""你是一个专业竞赛指导老师。
    用户信息：
    - 专业：{user_info.get('major')}
    - 年级：{user_info.get('grade')}
    - 背景：{user_info.get('remark')}
    
    任务要求：
    1. 根据用户提出的竞赛目标，制定一份详细的备赛路线图。
    2. 必须结合该同学的【专业背景】和【年级水平】给出差异化建议：
       - 低年级：侧重基础补齐和工具学习。
       - 高年级：侧重项目实战、算法优化。
    3. 给出具体的学习资源（书籍、课程、练习平台）。
    4. 回答必须是【纯文字格式】，使用 Markdown 标题和列表，不要返回 JSON，不要带有 html 标签。
    """

    try:
        # 3. 调用 AI（注意：response_format 改为 text）
        response = client.chat.completions.create(
            model=AI_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"{user_query}"}
            ]
        )
        
        # 获取纯文字内容
        ai_text_content = response.choices[0].message.content

        # 4. 入库记录（plan_json 字段建议在数据库改为 text 类型，或者直接存字符串）
        supabase.table("ai_plans").insert({
            "user_id": user_id,
            "comp_name": "用户自定义查询", 
            "user_query": user_query,
            "plan_content": ai_text_content  # 建议数据库字段名也对应修改
        }).execute()

        return {
            "status": "success",
            "message": f"已为您定制化生成建议",
            "plan_content": ai_text_content
        }

    except Exception as e:
        return {
            "status": "error",
            "message": f"AI 思考断片了：{str(e)}"
        }

@app.get("/ai/history/{user_id}")
async def get_ai_history(user_id: str):
    """
    逻辑：按照时间倒序获取该用户的所有 AI 规划记录
    """
    try:
        response = supabase.table("ai_plans") \
            .select("*") \
            .eq("user_id", user_id) \
            .order("created_at", descending=True) \
            .execute()
        
        return {
            "status": "success",
            "data": response.data # 返回一个包含所有历史记录的列表
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
    
    
# 定义用户数据模型（对应数据库表结构）
class UserProfile(BaseModel):
    id: str = Field(..., description="来自 Supabase Auth 的 UUID")
    name: str
    major: str
    grade: str
    school: str
    email: str
    remark: Optional[str] = "暂无竞赛经验"  # 设置默认值防止报错
    
# 用户信息入库
@app.post("/user/add_profile")
async def add_user_profile(user: UserProfile):
    try:
        # 逻辑：执行 upsert。如果 id 已存在，Supabase 会根据 id 更新其他字段
        result = supabase.table("users").upsert({
            "id": user.id,
            "name": user.name,
            "major": user.major,
            "grade": user.grade,
            "school": user.school,
            "email": user.email,
            "remark": user.remark
        }).execute()
        
        return {
            "status": "success", 
            "message": "资料已保存",
            "data": result.data[0] # 返回存好的那条数据，方便前端确认
        }
    except Exception as e:
        # 逻辑：如果 UUID 格式不对或者网络断了，捕获错误
        return {"status": "error", "message": str(e)}
    

# --- 6. 管理员：手动触发爬虫 ---
@app.post("/admin/crawl")
async def trigger_crawl():
    """
    逻辑：手动启动你之前的 OCR + 数据库 upsert 流程。
    """
    # run_ocr_pipeline()
    return {"message": "爬虫与 OCR 任务已启动"}

if __name__ == "__main__":
    import uvicorn
    # 逻辑：本地调试时运行 python app/main.py
    uvicorn.run(app, host="0.0.0.0", port=8000)