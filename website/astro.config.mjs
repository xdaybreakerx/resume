import { defineConfig } from 'astro/config'
import mdx from '@astrojs/mdx'
import react from '@astrojs/react'
import sitemap from '@astrojs/sitemap'
import tailwindcss from '@tailwindcss/vite'
import expressiveCode from 'astro-expressive-code'
import icon from 'astro-icon'
import { expressiveCodeOptions } from './src/site.config'

// https://astro.build/config
export default defineConfig({
    site: 'https://resume.xandersalathe.com',
    integrations: [expressiveCode(expressiveCodeOptions), sitemap(), mdx(), icon(), react()],
    vite: {
        plugins: [tailwindcss()]
    }
})
