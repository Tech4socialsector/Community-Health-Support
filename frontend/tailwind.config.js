import frappeUIPreset from 'frappe-ui/tailwind'

export default {
  presets: [frappeUIPreset],
  content: [
    './index.html',
    './src/**/*.{vue,js,ts,jsx,tsx}',
    './node_modules/frappe-ui/src/components/**/*.{vue,js,jsx,ts,tsx}',
  ],
  darkMode: 'class',
  theme: {
    extend: {
      // Brand colours, sampled from the app logo (public/logo-full.png):
      // navy-900 is the cross outline, forest-700 the green hills (the forest scale is now teal in the UI). The
      // other steps are lighter/darker shades of those two for tints,
      // hovers and dark mode. Named separately from frappe-ui's own
      // blue/green so the brand never shifts if that palette changes.
      colors: {
        navy: {
          50: '#eef2f9',
          100: '#d9e1f0',
          200: '#b3c2e0',
          300: '#7f97c6',
          400: '#4d6ca6',
          500: '#2e4b85',
          600: '#1f3769',
          700: '#152a54',
          800: '#0c1e40',
          900: '#031530',
        },
        forest: {
          50: '#f4f9f9',
          100: '#e3f0f0',
          200: '#c6e0e0',
          300: '#9bc8c9',
          400: '#63a5a8',
          500: '#3d878b',
          600: '#2f6f74',
          700: '#265c61',
          800: '#1f4a4f',
          900: '#183a3e',
        },
        // Programme accents for the Home page panels (Cancer, NCD, Mental
        // Health), muted to sit beside forest (MCH) and navy (Palliative).
        // White text passes 4.5:1 on 600 and up.
        // Cancer programme theme (awareness violet) and the cervical accent.
        // White text passes 4.5:1 on 600 and up.
        orchid: {
          50: '#f8f4fc',
          100: '#efe6f8',
          200: '#e0cdf0',
          300: '#c6a6e0',
          400: '#aa80cc',
          500: '#9262b8',
          600: '#7b4aa3',
          700: '#633a87',
          800: '#4c2c69',
          900: '#35204a',
        },
        lagoon: {
          50: '#effdfa',
          100: '#cdf9ef',
          200: '#9bf0df',
          300: '#5fdfca',
          500: '#14b8a6',
          600: '#0f766e',
          700: '#115e59',
          900: '#134e4a',
        },
        rosewood: {
          50: '#fbf0f4',
          100: '#f6dbe5',
          200: '#efc3d3',
          300: '#e099b3',
          600: '#9d2f55',
          700: '#832546',
          900: '#4a1528',
        },
        ochre: {
          50: '#fdf5ea',
          100: '#fae7cc',
          200: '#f1d2a8',
          300: '#e5b277',
          600: '#9a4a06',
          700: '#7f3d05',
          900: '#452103',
        },
        iris: {
          50: '#f4f2fb',
          100: '#e6e2f6',
          200: '#cec6ec',
          300: '#ab9fdc',
          600: '#57479a',
          700: '#47397f',
          900: '#271f47',
        },
      },
    },
  },
}
