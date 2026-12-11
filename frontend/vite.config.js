import react from '@vitejs/plugin-react'  // Vite가 React 문법(JSX)을 이해하게 해 주는 플러그인
import { defineConfig } from 'vite'  // 설정을 적는 함수 (편집기 자동완성용)

// https://vite.dev/config/
export default defineConfig({  // 이 파일이 내보내는 Vite 설정
  plugins: [react()],  // React 플러그인 사용
  server: {  // 개발 서버(npm run dev) 설정
    proxy: {  // 다른 서버로 넘겨줄 주소 규칙
      '/api': 'http://127.0.0.1:8000',  // /api로 시작하는 요청은 Django(8000번)로 그대로 넘김
    },  // proxy 끝
  },  // server 끝
})  // 설정 끝

