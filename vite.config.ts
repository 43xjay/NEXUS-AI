import {defineConfig} from "vite";
export default defineConfig({
  server:{
    host:"127.0.0.1",port:5173,strictPort:true,
    proxy:{
      "/api":{target:"http://127.0.0.1:3000"},
      "/ws":{target:"ws://127.0.0.1:3000",ws:true}
    }
  },
  build:{rolldownOptions:{output:{codeSplitting:{groups:[
      {name:"charts",test:/lightweight-charts|fancy-canvas/},
      {name:"react",test:/node_modules\/(react|react-dom|scheduler)\//},
  ]}}}}
})
