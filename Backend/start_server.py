import sys
import os

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, '.')

print('🚀 Starting TraceMind API Server...')

try:
    from dotenv import load_dotenv
    from pathlib import Path

    ROOT = Path('.')
    load_dotenv(ROOT / '.env')

    from mvc.app_factory import app

    print('✅ Application loaded successfully!')
    print('🌐 Starting FastAPI server on http://127.0.0.1:8000')
    print('📚 Available repos: class-track-43aba04e88 (with YOLO code)')
    print('🔍 You can now make HTTP requests to query YOLO usage')
    print('')
    print('To test YOLO query, use this curl command in another terminal:')
    print('curl -X POST "http://127.0.0.1:8000/query" \\')
    print('     -H "Content-Type: application/json" \\')
    print('     -d "{\\"repo_id\\":\\"class-track-43aba04e88\\",\\"query\\":\\"What is YOLO used for in this project\\",\\"include_graph\\":false}"')
    print('')

    # Start the server
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=8000, reload=False)

except Exception as e:
    print(f'❌ Failed to start server: {e}')
    import traceback
    traceback.print_exc()