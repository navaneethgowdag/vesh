/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Heritage Luxury Wardrobe Official Palette (TailorBird Editorial)
        heritage: {
          espresso: '#25231F',   // Main typography and dark surfaces
          champagne: '#EAE3D8',  // Soft section backgrounds
          ivory: '#F8F6F1',      // Main page background
          brass: '#75624D',      // Primary accent (Antique Brass)
          olive: '#526052',      // Secondary accent (Deep Olive)
          taupe: '#A68B72',      // Supporting elements (Warm Taupe)
          stone: '#B8A99A',      // Borders and muted details (Stone)
          white: '#FFFFFF',      // Clean content surfaces (Pure White)
          // Dark luxury complementary variants
          darkBg: '#181614',
          darkSurface: '#211E1B',
          darkBorder: '#36322D',
          darkText: '#F8F6F1',
          darkMuted: '#A68B72',
          darkSubtle: '#2A2622',
        },

        // Modern Fashion Utility Official Palette
        wardrobe: {
          bg: '#FAFAF7',
          surface: '#F0F1EC',
          garment: '#EAECE7',
          ink: '#20231F',
          muted: '#747970',
          accent: '#52664A',
          accentHover: '#3E5137',
          accentSoft: '#E0E8DB',
          border: '#DFE2DB',
          error: '#B44D4D',
          darkBg: '#171614',
          darkSurface: '#201E1B',
          darkGarment: '#24221F',
          darkBorder: '#302E29',
          darkText: '#F2EFE9',
          darkMuted: '#A3A098',
          darkAccent: '#78916C',
        },

        // Editorial Atelier Official Palette (aligned to Intelligent Wardrobe)
        atelier: {
          aubergine: '#222321',
          porcelain: '#F7F6F2',
          oxblood: '#713D46',
          rose: '#C8A4A8',
          camel: '#B5A895',
          white: '#FFFFFF',
          olive: '#626B54',
          taupe: '#DEDDD7',
          error: '#9E3B40',
          success: '#4D6B53',
          darkBg: '#171614',
          darkSurface: '#201E1B',
          darkBorder: '#302E29',
          darkText: '#F2EFE9',
          darkMuted: '#A3A098',
        },

        // Official TailorBird Editorial Fashion Palette
        brand: {
          ink: '#29202B',        // Midnight Aubergine
          ivory: '#F3EEE8',      // Porcelain
          sage: '#6D7068',       // Slate Olive
          stone: '#DCD4CC',      // Soft Taupe
          taupe: '#B49B82',      // Muted Camel
          olive: '#743C49',      // Oxblood
          deep: '#29202B',       // Midnight Aubergine
          muted: '#6D7068',      // Slate Olive
          sand: '#D5A6A0',       // Dusty Rose
          dark: '#1A151C',       // Dark Atelier Canvas
          darkSurface: '#241D27',// Dark Atelier Surface
          darkSubtle: '#2C2430', // Dark Atelier Subtle
          darkBorder: '#392F3E', // Dark Atelier Border
        },

        // Surface Design Tokens (Dynamic CSS Variable Mapping)
        luxury: {
          bg: 'var(--luxury-bg, #F8F6F1)',
          surface: 'var(--luxury-surface, #FFFFFF)',
          surfaceSubtle: 'var(--luxury-surface-subtle, #F1EEE7)',
          elevated: 'var(--luxury-elevated, #FFFFFF)',
          text: 'var(--luxury-text, #202321)',
          textMuted: 'var(--luxury-text-muted, #777C75)',
          primary: 'var(--luxury-primary, #202321)',
          secondary: 'var(--luxury-secondary, #727D69)',
          muted: 'var(--luxury-muted, #777C75)',
          champagne: 'var(--luxury-champagne, #899783)',
          olive: 'var(--luxury-olive, #727D69)',
          border: 'var(--luxury-border, #E4DFD5)',
          borderSubtle: 'var(--luxury-border-subtle, #EFECE4)',
          espresso: 'var(--luxury-espresso, #202321)',
          // Dark Tokens
          'dark-bg': 'var(--luxury-dark-bg, #141715)',
          'dark-surface': 'var(--luxury-dark-surface, #1C201D)',
          'dark-surfaceSubtle': 'var(--luxury-dark-surface-subtle, #252A26)',
          'dark-text': 'var(--luxury-dark-text, #F8F6F1)',
          'dark-textMuted': 'var(--luxury-dark-text-muted, #A2A89F)',
          'dark-border': 'var(--luxury-dark-border, #2E3530)',
          'dark-champagne': 'var(--luxury-dark-champagne, #899783)',
          'dark-espresso': 'var(--luxury-dark-espresso, #141715)',
        },

        // Backward compatibility scales refined to fashion palette
        champagne: {
          DEFAULT: '#899783',
          50: '#F7F8F6',
          100: '#EFF2ED',
          200: '#DDE2D9',
          300: '#C2CBC0',
          400: '#A4B0A1',
          500: '#899783',
          600: '#727D69',
          700: '#5A6353',
          800: '#434A3E',
          900: '#2E332B',
        },
        olive: {
          DEFAULT: '#727D69',
          50: '#F5F7F4',
          100: '#EAEFE8',
          200: '#D5DFD2',
          300: '#B8C7B3',
          400: '#95A68F',
          500: '#727D69',
          600: '#5C6554',
          700: '#474E41',
          800: '#343930',
          900: '#202321',
        },
        espresso: {
          DEFAULT: '#202321',
          50: '#F8F6F1',
          100: '#E9E6DE',
          200: '#D8D3C8',
          300: '#B5AA99',
          400: '#777C75',
          500: '#50564E',
          600: '#3A3F38',
          700: '#292D29',
          800: '#202321',
          900: '#141715',
          950: '#0C0E0D',
        },
        cream: {
          50: '#FFFFFF',
          100: '#FDFCF9',
          200: '#F8F6F1',
          300: '#E9E6DE',
        },
        sand: {
          50: '#F8F6F1',
          100: '#E9E6DE',
          200: '#D8D3C8',
          300: '#C5BEB0',
          400: '#B5AA99',
          500: '#777C75',
        },
        cognac: {
          DEFAULT: '#899783',
          50: '#F7F8F6',
          100: '#EFF2ED',
          200: '#DDE2D9',
          300: '#C2CBC0',
          400: '#A4B0A1',
          500: '#899783',
          600: '#727D69',
          700: '#5A6353',
          800: '#434A3E',
          900: '#2E332B',
        },
        charcoal: {
          50: '#F8F6F1',
          100: '#E9E6DE',
          200: '#D8D3C8',
          300: '#A2A89F',
          400: '#777C75',
          500: '#50564E',
          600: '#3A3F38',
          700: '#292D29',
          800: '#202321',
          900: '#141715',
          950: '#0C0E0D',
        },
        sage: {
          50: '#F7F8F6',
          100: '#EFF2ED',
          200: '#DDE2D9',
          300: '#C2CBC0',
          400: '#A4B0A1',
          500: '#899783',
          600: '#727D69',
          700: '#5A6353',
          800: '#434A3E',
          900: '#2E332B',
        },
      },
      fontFamily: {
        sans: [
          '"General Sans"',
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          'Roboto',
          'sans-serif',
        ],
        display: [
          '"General Sans"',
          '-apple-system',
          'BlinkMacSystemFont',
          'sans-serif',
        ],
        condensed: [
          '"Barlow Condensed"',
          '"General Sans"',
          'sans-serif',
        ],
        serif: [
          '"Barlow Condensed"',
          '"General Sans"',
          'sans-serif',
        ],
        editorial: [
          '"Barlow Condensed"',
          '"General Sans"',
          'sans-serif',
        ],
        mono: [
          '"General Sans"',
          'ui-sans-serif',
          'system-ui',
          'sans-serif',
        ],
      },
      boxShadow: {
        'subtle': '0 1px 2px 0 rgba(32, 35, 33, 0.04)',
        'soft-sm': '0 1px 3px 0 rgba(32, 35, 33, 0.06)',
        'soft': '0 2px 6px -1px rgba(32, 35, 33, 0.07), 0 1px 3px -1px rgba(32, 35, 33, 0.04)',
        'soft-md': '0 4px 12px -2px rgba(32, 35, 33, 0.08), 0 2px 4px -2px rgba(32, 35, 33, 0.04)',
        'soft-lg': '0 8px 24px -4px rgba(32, 35, 33, 0.09), 0 4px 8px -4px rgba(32, 35, 33, 0.03)',
        'soft-xl': '0 16px 36px -6px rgba(32, 35, 33, 0.12), 0 6px 12px -4px rgba(32, 35, 33, 0.04)',
        'dark-soft': '0 2px 8px 0 rgba(0, 0, 0, 0.35)',
        'dark-lg': '0 8px 24px -2px rgba(0, 0, 0, 0.55)',
      },
      borderRadius: {
        'xs': '4px',
        'sm': '6px',
        DEFAULT: '8px',
        'md': '10px',
        'lg': '14px',
        'xl': '18px',
        '2xl': '22px',
        '3xl': '28px',
        'full': '9999px',
      },
    },
  },
  plugins: [],
}
