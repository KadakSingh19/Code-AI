import sys
import os

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, '.')

print('🚀 Starting TraceMind Application...')

try:
    from fastapi.testclient import TestClient
    from dotenv import load_dotenv
    from pathlib import Path

    ROOT = Path('.')
    load_dotenv(ROOT / '.env')

    from mvc.app_factory import app

    client = TestClient(app)

    print('✅ Application loaded successfully!')

    # Test health endpoint
    print('\n🏥 Health Check:')
    response = client.get('/health')
    print(f'Status: {response.status_code}')

    if response.status_code == 200:
        health_data = response.json()
        print(f'✅ Status: {health_data["status"]}')
        print(f'✅ Vector DB: {health_data["vector_db"]}')
        print(f'✅ Graph Interface: {health_data["graph_interface"]}')
        print(f'✅ Groq Connected: {health_data["groq_connected"]}')
        print(f'✅ Ready Repos: {len(health_data["details"]["repo_ids"])}')
        repos = health_data['details']['repo_ids']
        print(f'Repos: {repos}')

    print('\n🎯 Application is RUNNING and READY!')
    print('\n💡 You can now query the application about YOLO usage in class-track repo')

    # Test YOLO query
    print('\n🔍 Testing YOLO Query...')
    query_data = {
        'repo_id': 'class-track-43aba04e88',
        'query': 'What is the use of YOLO in this project and what are its latency and performance metrics?',
        'include_graph': False
    }

    try:
        response = client.post('/query', json=query_data, timeout=30)
        print(f'Query Status: {response.status_code}')

        if response.status_code == 200:
            result = response.json()
            print('\n📝 APPLICATION RESPONSE:')
            print('=' * 60)
            answer = result.get('answer', 'No answer field found')
            print(answer)
            print('=' * 60)
        else:
            print(f'❌ Query failed: {response.text}')

    except Exception as e:
        print(f'❌ Query error: {e}')

except Exception as e:
    print(f'❌ Failed to start application: {e}')
    import traceback
    traceback.print_exc()