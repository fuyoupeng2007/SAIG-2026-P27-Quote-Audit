import {defineConfig} from 'vite'
import tailwindcss from '@tailwindcss/vite'
export default defineConfig({plugins:[tailwindcss()],server:{host:'127.0.0.1',port:3002,strictPort:true,open:false},preview:{host:'127.0.0.1',port:3002,strictPort:true}})
