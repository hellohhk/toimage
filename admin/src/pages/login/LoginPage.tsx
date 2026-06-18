import { LockOutlined, MailOutlined } from '@ant-design/icons';
import { Button, Card, Form, Input, Typography } from 'antd';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { authService, type LoginPayload } from '../../services/auth';
import { useAuthStore } from '../../store/authStore';

export default function LoginPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((state) => state.setSession);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (values: LoginPayload) => {
    setLoading(true);
    try {
      const result = await authService.login(values);
      setSession(result.access_token, result.admin);
      navigate('/dashboard', { replace: true });
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card className="login-card">
      <Typography.Title level={3}>管理员登录</Typography.Title>
      <Typography.Paragraph type="secondary">
        使用管理员账号进入 Image Agent 管理后台。
      </Typography.Paragraph>
      <Form<LoginPayload> layout="vertical" requiredMark={false} onFinish={handleSubmit}>
        <Form.Item
          label="邮箱"
          name="email"
          rules={[
            { required: true, message: '请输入邮箱' },
            { type: 'email', message: '邮箱格式不正确' },
          ]}
        >
          <Input prefix={<MailOutlined />} placeholder="admin@example.com" size="large" />
        </Form.Item>
        <Form.Item label="密码" name="password" rules={[{ required: true, message: '请输入密码' }]}>
          <Input.Password prefix={<LockOutlined />} placeholder="请输入密码" size="large" />
        </Form.Item>
        <Button type="primary" htmlType="submit" size="large" block loading={loading}>
          登录
        </Button>
      </Form>
    </Card>
  );
}