import typescriptParser from '@typescript-eslint/parser'
import astro from 'eslint-plugin-astro'

export default [
	...astro.configs.recommended,
	{
		files: ['**/*.{js,jsx,ts,tsx}'],
		languageOptions: {
			parser: typescriptParser
		}
	}
]
