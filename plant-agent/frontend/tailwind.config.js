/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // 浅蓝科技主色，组件里统一用 brand-* 引用
        brand: {
          50: '#eff8ff',
          100: '#dbeefe',
          200: '#bfe3fe',
          300: '#93d3fd',
          400: '#60bafa',
          500: '#3b9df6',
          600: '#257eeb',
          700: '#1d66d8',
          800: '#1e55af',
          900: '#1e498a',
        },
      },
      boxShadow: {
        // 卡片与输入框的柔和投影
        soft: '0 12px 40px -16px rgba(37, 126, 235, 0.28)',
        bar: '0 -8px 30px -18px rgba(30, 73, 138, 0.35)',
      },
      keyframes: {
        blink: {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0' },
        },
        'fade-up': {
          from: { opacity: '0', transform: 'translateY(8px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-10px)' },
        },
      },
      animation: {
        blink: 'blink 1s step-end infinite',
        'fade-up': 'fade-up 0.25s ease-out both',
        float: 'float 8s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
