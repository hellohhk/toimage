# Mobile — SuiXin Image (Flutter App)

> **Note**: 完整项目说明请参阅根目录 [README.md](../README.md)。

本目录是移动端应用的独立说明。

## 快速启动

```bash
cd mobile

# 安装依赖
flutter pub get

# 运行（Android 模拟器）
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

当前默认只启用 Android 支付。iOS 代码保留，但需要后续显式补原生工程和开启配置。

## 环境要求

- Flutter SDK >= 3.0
- Android Studio（Android 开发）
- Xcode（仅在后续启用 iOS 时需要）

## 配置步骤

### 1. Supabase 配置

编辑 `lib/core/supabase/supabase_client.dart`，填入真实地址和 Anon Key：

```dart
await Supabase.initialize(
  url: 'https://your-project.supabase.co',
  anonKey: 'your-anon-key-here',
);
```

### 2. 后端地址配置

`baseUrl` 通过 `--dart-define` 注入，支持多环境快速切换：

```bash
# Android 模拟器
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

如后续启用 iOS，模拟器可使用 `API_BASE_URL=http://localhost:8000`。

## 目录结构

```
mobile/
├── lib/
│   ├── main.dart              # 入口
│   ├── app.dart              # Router + 全局 shell
│   ├── core/
│   │   ├── api/              # Dio HTTP 客户端
│   │   ├── auth/             # Riverpod 认证状态
│   │   ├── billing/          # IAP + 后端计费
│   │   ├── constants/        # API 常量
│   │   ├── models/           # 数据模型
│   │   ├── repositories/     # 数据仓库
│   │   ├── storage/         # 安全存储
│   │   ├── supabase/        # Supabase 初始化
│   │   └── theme/           # Material 3 主题
│   ├── features/             # 按页面组织
│   │   ├── home/            # 首页
│   │   ├── text_to_image/   # 文生图
│   │   ├── image_to_image/  # 图生图
│   │   ├── image_fusion/   # 多图融合
│   │   ├── image_edit/     # 图片编辑
│   │   ├── job/            # 任务轮询 + 结果
│   │   ├── history/        # 历史记录
│   │   ├── billing/        # 计费中心
│   │   └── profile/        # 个人中心
│   └── shared/widgets/      # 可复用组件
└── pubspec.yaml
```

## 构建

```bash
# Debug APK
flutter build apk --debug

# Release APK
flutter build apk --release
```

iOS 构建命令暂不作为当前默认交付路径。

## 状态管理

使用 Riverpod 进行全局状态管理：

| Provider | 类型 | 说明 |
|----------|------|------|
| `authProvider` | `StateNotifierProvider` | 认证状态 |
| `userProvider` | `StateNotifierProvider` | 用户信息 |
| `billingProvider` | `StateNotifierProvider` | 计费状态（含购买流程） |
| `jobPollingProvider` | `StateNotifierProvider.autoDispose` | 任务轮询（离开页面自动释放） |

## 路由

使用 GoRouter 管理路由，认证守卫自动重定向未登录用户到 `/login`。
