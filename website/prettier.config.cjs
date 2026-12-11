/** @type {import("prettier").Config} */
module.exports = {
  // i am just using the standard config, change if you need something else
  ...require('prettier-config-standard'),
  tailwindStylesheet: './src/styles/app.css',
  plugins: [
    'prettier-plugin-astro',
    'prettier-plugin-tailwindcss'
  ],
  overrides: [
    {
      files: '*.astro',
      options: {
        parser: 'astro'
      }
    },
  ],
  useTabs: true,
  singleQuote: true,
  trailingComma: 'none',
  printWidth: 100
}
