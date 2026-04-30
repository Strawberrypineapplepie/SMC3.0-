# SMC 视频轮询监测系统

## 系统架构
- 后端: Python Flask + WebSocket
- 前端: HTML5 + JavaScript (单页面应用)
- AI图像检测: 支持多种API接口

## 功能特性
1. 会议管理 - 选择和管理多个会议
2. 轮询分组 - 支持多组轮询，每组可设置主会场和备用会场
3. 实时监测 - 通过SMC3.0 API获取缩略图进行AI检测
4. 自动切换 - 发现异常自动切换到备用会场
5. 多会场选看 - 不同会场可选择观看不同轮询组

## API接口
- SMC地址: 10.0.20.40
- 认证方式: HTTP Basic Auth + Token
- 缩略图: /online/conferences/{confId}/participants/{partId}/previewImage

## 配置文件
- config.py - 系统配置
