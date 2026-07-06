import {
  Alert,
  Button,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
  type TableProps,
} from 'antd';
import { useCallback, useEffect, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import { isApiErrorHandled } from '../../services/api';
import {
  configsService,
  type AccountCreationConfigPayload,
  type ConfigListParams,
  type ConfigPayload,
  type ImageModelConfigPayload,
  type OldPhotoRestoreConfigPayload,
  type SmtpConfigPayload,
  type ZpayConfigPayload,
} from '../../services/configs';
import { formatDateTime } from '../../utils/format';

type ConfigTablePagination = NonNullable<TableProps<ConfigPayload>['pagination']>;

type ConfigFilterValues = {
  keyword?: string;
};

type ConfigFormValues = {
  value: string;
  description?: string;
};

type AccountCreationFormValues = AccountCreationConfigPayload;

type OldPhotoRestoreFormValues = Pick<OldPhotoRestoreConfigPayload, 'prompt'>;

type SmtpFormValues = Omit<SmtpConfigPayload, 'password_configured' | 'password_masked'> & {
  password?: string;
  test_email?: string;
};

type ImageModelFormValues = Omit<
  ImageModelConfigPayload,
  'api_key_configured' | 'api_key_masked' | 'backup_image_model_api_key_configured' | 'backup_image_model_api_key_masked'
> & {
  api_key?: string;
  backup_image_model_api_key?: string;
  backup_image_model_clear_api_key?: boolean;
};

type ZpayFormValues = Omit<ZpayConfigPayload, 'key_configured' | 'key_masked' | 'supported_pay_types'> & {
  key?: string;
  supported_pay_types?: string;
};

const stringifyJson = (value: unknown) => JSON.stringify(value ?? null, null, 2);

const toListParams = (filters: ConfigFilterValues, page: number, pageSize: number): ConfigListParams => ({
  keyword: filters.keyword?.trim() || undefined,
  page,
  page_size: pageSize,
});

export default function ConfigsPage() {
  return (
    <PageContainer title="系统配置" description="维护平台运行参数和安全运行时配置。">
      <Tabs
        defaultActiveKey="general"
        items={[
          { key: 'general', label: '通用配置', children: <GeneralConfigs /> },
          { key: 'account-creation', label: '账号创建', children: <AccountCreationConfigPanel /> },
          { key: 'old-photo-restore', label: '老照片修复', children: <OldPhotoRestoreConfigPanel /> },
          { key: 'smtp', label: 'SMTP', children: <SmtpConfigPanel /> },
          { key: 'image-model', label: '图像模型', children: <ImageModelConfigPanel /> },
          { key: 'zpay', label: 'Zpay 易支付', children: <ZpayConfigPanel /> },
        ]}
      />
    </PageContainer>
  );
}

function AccountCreationConfigPanel() {
  const [form] = Form.useForm<AccountCreationFormValues>();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await configsService.getAccountCreation();
      form.setFieldsValue(data);
    } finally {
      setLoading(false);
    }
  }, [form]);

  useEffect(() => {
    queueMicrotask(() => {
      void load();
    });
  }, [load]);

  const submit = async () => {
    const values = await form.validateFields();
    const initialCredits = Math.trunc(Number(values.initial_credits ?? 0));
    setSubmitting(true);
    try {
      await configsService.updateAccountCreation({
        initial_credits: initialCredits,
      });
      message.success('账号创建配置已保存');
      await load();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Form<AccountCreationFormValues> form={form} layout="vertical" disabled={loading} className="config-secure-form">
      <Alert
        type="info"
        showIcon
        message="该配置只影响保存后新创建的账号，不会修改已有用户的积分余额。"
        className="config-secure-alert"
      />
      <Form.Item
        label="新账号初始积分"
        name="initial_credits"
        rules={[{ required: true, message: '请输入新账号初始积分' }]}
      >
        <InputNumber min={0} max={1000000} precision={0} className="config-input-number" />
      </Form.Item>
      <Space>
        <Permission permission="configs:update">
          <Button type="primary" loading={submitting} onClick={submit}>保存账号创建配置</Button>
        </Permission>
      </Space>
    </Form>
  );
}

function OldPhotoRestoreConfigPanel() {
  const [form] = Form.useForm<OldPhotoRestoreFormValues>();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [defaultPrompt, setDefaultPrompt] = useState('');
  const [usingDefault, setUsingDefault] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await configsService.getOldPhotoRestore();
      setDefaultPrompt(data.default_prompt);
      setUsingDefault(data.is_default);
      form.setFieldsValue({ prompt: data.prompt });
    } finally {
      setLoading(false);
    }
  }, [form]);

  useEffect(() => {
    queueMicrotask(() => {
      void load();
    });
  }, [load]);

  const submit = async () => {
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await configsService.updateOldPhotoRestore({
        prompt: values.prompt.trim(),
      });
      message.success('老照片修复提示词已保存');
      await load();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Form<OldPhotoRestoreFormValues> form={form} layout="vertical" disabled={loading} className="config-secure-form">
      <Alert
        type="info"
        showIcon
        message="该提示词由后端创建老照片修复任务时自动注入，用户端不需要也不能传入提示词。"
        className="config-secure-alert"
      />
      <Form.Item
        label="修复提示词"
        name="prompt"
        rules={[
          { required: true, whitespace: true, message: '请输入老照片修复提示词' },
          { max: 4000, message: '提示词最多 4000 个字符' },
        ]}
      >
        <Input.TextArea rows={10} showCount maxLength={4000} />
      </Form.Item>
      <Space wrap>
        <Permission permission="configs:update">
          <Button type="primary" loading={submitting} onClick={submit}>保存老照片修复提示词</Button>
        </Permission>
        <Button
          onClick={() => {
            form.setFieldsValue({ prompt: defaultPrompt });
          }}
        >
          恢复默认内容
        </Button>
        <Tag color={usingDefault ? 'default' : 'blue'}>{usingDefault ? '当前使用默认提示词' : '当前使用自定义提示词'}</Tag>
      </Space>
    </Form>
  );
}

function GeneralConfigs() {
  const [filterForm] = Form.useForm<ConfigFilterValues>();
  const [configForm] = Form.useForm<ConfigFormValues>();
  const [configs, setConfigs] = useState<ConfigPayload[]>([]);
  const [filters, setFilters] = useState<ConfigFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [editingConfig, setEditingConfig] = useState<ConfigPayload | null>(null);

  const loadConfigs = useCallback(async () => {
    setLoading(true);
    try {
      const result = await configsService.list(toListParams(filters, page, pageSize));
      setConfigs(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        message.error(error instanceof Error ? error.message : '系统配置加载失败');
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadConfigs();
    });
  }, [loadConfigs]);

  const openEdit = async (config: ConfigPayload) => {
    setDrawerOpen(true);
    setDetailLoading(true);
    try {
      const result = await configsService.detail(config.key);
      setEditingConfig(result.config);
      configForm.setFieldsValue({
        value: stringifyJson(result.config.value),
        description: result.config.description ?? undefined,
      });
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        message.error(error instanceof Error ? error.message : '配置详情加载失败');
      }
    } finally {
      setDetailLoading(false);
    }
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditingConfig(null);
    configForm.resetFields();
  };

  const submitConfig = async () => {
    const values = await configForm.validateFields();
    if (!editingConfig) return;

    let parsedValue: unknown;
    try {
      parsedValue = JSON.parse(values.value);
    } catch {
      message.error('配置值不是合法 JSON');
      return;
    }

    Modal.confirm({
      title: '确认修改系统配置',
      content: `即将修改配置 ${editingConfig.key}。`,
      okText: '确认修改',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setSubmitting(true);
        try {
          await configsService.update(editingConfig.key, {
            value: parsedValue,
            description: values.description,
          });
          message.success('配置已更新');
          closeDrawer();
          await loadConfigs();
        } finally {
          setSubmitting(false);
        }
      },
    });
  };

  const columns: TableProps<ConfigPayload>['columns'] = [
    { title: '配置键', dataIndex: 'key', width: 220 },
    {
      title: '配置值',
      dataIndex: 'value',
      render: (value: unknown) => <Typography.Text code>{stringifyJson(value).slice(0, 160)}</Typography.Text>,
    },
    { title: '说明', dataIndex: 'description', render: (value: string | null) => value || '-' },
    { title: '更新时间', dataIndex: 'updated_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 100,
      render: (_, record) => (
        <Permission permission="configs:update">
          <Button type="link" size="small" onClick={() => openEdit(record)}>编辑</Button>
        </Permission>
      ),
    },
  ];

  const pagination: ConfigTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 项配置`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <>
      <Space direction="vertical" size={16} className="full-width">
        <Form<ConfigFilterValues>
          form={filterForm}
          layout="inline"
          onFinish={(values) => {
            setFilters(values);
            setPage(1);
          }}
        >
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索配置键 / 说明" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">查询</Button>
              <Button
                onClick={() => {
                  filterForm.resetFields();
                  setFilters({});
                  setPage(1);
                }}
              >
                重置
              </Button>
            </Space>
          </Form.Item>
        </Form>

        <Table<ConfigPayload>
          rowKey="key"
          loading={loading}
          dataSource={configs}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1000 }}
          locale={{ emptyText: <Empty description="暂无系统配置" /> }}
        />
      </Space>

      <Drawer
        title={editingConfig ? `编辑配置：${editingConfig.key}` : '编辑配置'}
        width={720}
        open={drawerOpen}
        onClose={closeDrawer}
        destroyOnHidden
        extra={(
          <Space>
            <Button onClick={closeDrawer}>取消</Button>
            <Button type="primary" loading={submitting} onClick={submitConfig}>保存</Button>
          </Space>
        )}
      >
        <Table dataSource={[]} columns={[]} loading={detailLoading} pagination={false} showHeader={false} />
        {!detailLoading ? (
          <Form<ConfigFormValues> form={configForm} layout="vertical">
            <Form.Item label="配置值 JSON" name="value" rules={[{ required: true, message: '请输入 JSON 配置值' }]}>
              <Input.TextArea rows={16} className="json-editor" />
            </Form.Item>
            <Form.Item label="说明" name="description">
              <Input.TextArea rows={3} />
            </Form.Item>
          </Form>
        ) : null}
      </Drawer>
    </>
  );
}

function SmtpConfigPanel() {
  const [form] = Form.useForm<SmtpFormValues>();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [passwordStatus, setPasswordStatus] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await configsService.getSmtp();
      setPasswordStatus(data.password_configured ? data.password_masked || 'configured' : 'not configured');
      form.setFieldsValue({ ...data, password: '', test_email: data.from_email || undefined });
    } finally {
      setLoading(false);
    }
  }, [form]);

  useEffect(() => {
    queueMicrotask(() => {
      void load();
    });
  }, [load]);

  const submit = async () => {
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await configsService.updateSmtp({
        enabled: values.enabled,
        host: values.host,
        port: values.port,
        username: values.username,
        password: values.password?.trim() || undefined,
        from_email: values.from_email,
        from_name: values.from_name,
        use_tls: values.use_tls,
        use_ssl: values.use_ssl,
        timeout_seconds: values.timeout_seconds,
        code_subject: values.code_subject,
        code_template: values.code_template,
      });
      message.success('SMTP 配置已保存');
      await load();
    } finally {
      setSubmitting(false);
    }
  };

  const test = async () => {
    const toEmail = form.getFieldValue('test_email');
    if (!toEmail) {
      message.warning('请输入测试收件邮箱');
      return;
    }
    await configsService.testSmtp(toEmail);
    message.success('测试邮件已发送');
  };

  return (
    <Form<SmtpFormValues> form={form} layout="vertical" disabled={loading} className="config-secure-form">
      <Alert
        type="info"
        showIcon
        message="SMTP 密码不会返回到前端；留空保存会保留现有密码。"
        className="config-secure-alert"
      />
      <Form.Item label="启用" name="enabled" valuePropName="checked">
        <Switch />
      </Form.Item>
      <Space size={16} wrap className="full-width">
        <Form.Item label="Host" name="host" rules={[{ required: true, message: '请输入 SMTP host' }]}>
          <Input className="config-input-wide" />
        </Form.Item>
        <Form.Item label="Port" name="port" rules={[{ required: true, message: '请输入端口' }]}>
          <InputNumber min={1} max={65535} className="config-input-number" />
        </Form.Item>
      </Space>
      <Form.Item label="Username" name="username" rules={[{ required: true, message: '请输入用户名' }]}>
        <Input />
      </Form.Item>
      <Form.Item label={`Password (${passwordStatus})`} name="password">
        <Input.Password placeholder="留空表示保留当前密码" autoComplete="new-password" />
      </Form.Item>
      <Space size={16} wrap className="full-width">
        <Form.Item label="From email" name="from_email" rules={[{ required: true, message: '请输入发件邮箱' }, { type: 'email', message: '邮箱格式不正确' }]}>
          <Input className="config-input-wide" />
        </Form.Item>
        <Form.Item label="From name" name="from_name" rules={[{ required: true, message: '请输入发件名称' }]}>
          <Input className="config-input-wide" />
        </Form.Item>
      </Space>
      <Space size={24}>
        <Form.Item label="Use TLS" name="use_tls" valuePropName="checked">
          <Switch />
        </Form.Item>
        <Form.Item label="Use SSL" name="use_ssl" valuePropName="checked">
          <Switch />
        </Form.Item>
        <Form.Item label="Timeout seconds" name="timeout_seconds" rules={[{ required: true, message: '请输入超时时间' }]}>
          <InputNumber min={1} max={120} className="config-input-number" />
        </Form.Item>
      </Space>
      <Form.Item label="验证码邮件标题" name="code_subject" rules={[{ required: true, message: '请输入邮件标题' }]}>
        <Input />
      </Form.Item>
      <Form.Item label="验证码邮件模板" name="code_template" rules={[{ required: true, message: '请输入邮件模板' }]}>
        <Input.TextArea rows={5} />
      </Form.Item>
      <Form.Item label="测试收件邮箱" name="test_email" rules={[{ type: 'email', message: '邮箱格式不正确' }]}>
        <Input />
      </Form.Item>
      <Space>
        <Permission permission="configs:update">
          <Button type="primary" loading={submitting} onClick={submit}>保存 SMTP</Button>
        </Permission>
        <Permission permission="configs:update">
          <Button onClick={test}>发送测试邮件</Button>
        </Permission>
        <Tag>{passwordStatus}</Tag>
      </Space>
    </Form>
  );
}

function ImageModelConfigPanel() {
  const [form] = Form.useForm<ImageModelFormValues>();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [apiKeyStatus, setApiKeyStatus] = useState('');
  const [backupApiKeyStatus, setBackupApiKeyStatus] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await configsService.getImageModel();
      setApiKeyStatus(data.api_key_configured ? data.api_key_masked || 'configured' : 'not configured');
      setBackupApiKeyStatus(
        data.backup_image_model_api_key_configured
          ? data.backup_image_model_api_key_masked || 'configured'
          : 'not configured',
      );
      form.setFieldsValue({
        ...data,
        api_key: '',
        backup_image_model_api_key: '',
        backup_image_model_clear_api_key: false,
      });
    } finally {
      setLoading(false);
    }
  }, [form]);

  useEffect(() => {
    queueMicrotask(() => {
      void load();
    });
  }, [load]);

  const submit = async () => {
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await configsService.updateImageModel({
        enabled: values.enabled,
        provider: values.provider,
        base_url: values.base_url,
        api_key: values.api_key?.trim() || undefined,
        model: values.model,
        timeout_seconds: values.timeout_seconds,
        backup_image_model_enabled: values.backup_image_model_enabled,
        backup_image_model_base_url: values.backup_image_model_base_url,
        backup_image_model_api_key: values.backup_image_model_clear_api_key
          ? undefined
          : values.backup_image_model_api_key?.trim() || undefined,
        backup_image_model_clear_api_key: Boolean(values.backup_image_model_clear_api_key),
        backup_image_model_name: values.backup_image_model_name,
        backup_image_model_reply_type: values.backup_image_model_reply_type,
      });
      message.success('图像模型配置已保存');
      await load();
    } finally {
      setSubmitting(false);
    }
  };

  const test = async () => {
    await configsService.testImageModel();
    message.success('图像模型配置检查通过');
  };

  return (
    <Form<ImageModelFormValues> form={form} layout="vertical" disabled={loading} className="config-secure-form">
      <Alert
        type="info"
        showIcon
        message="API Key 不会返回到前端；留空保存会保留现有 Key。"
        className="config-secure-alert"
      />
      <Form.Item label="启用" name="enabled" valuePropName="checked">
        <Switch />
      </Form.Item>
      <Form.Item label="Provider" name="provider" rules={[{ required: true, message: '请输入 provider' }]}>
        <Input />
      </Form.Item>
      <Form.Item label="Base URL" name="base_url" rules={[{ required: true, message: '请输入 base URL' }]}>
        <Input placeholder="https://api.openai.com/v1" />
      </Form.Item>
      <Form.Item label={`API Key (${apiKeyStatus})`} name="api_key">
        <Input.Password placeholder="留空表示保留当前 Key" autoComplete="new-password" />
      </Form.Item>
      <Space size={16} wrap className="full-width">
        <Form.Item label="Model" name="model" rules={[{ required: true, message: '请输入模型名' }]}>
          <Input className="config-input-wide" placeholder="gpt-image-2" />
        </Form.Item>
        <Form.Item label="Timeout seconds" name="timeout_seconds" rules={[{ required: true, message: '请输入超时时间' }]}>
          <InputNumber min={1} max={300} className="config-input-number" />
        </Form.Item>
      </Space>
      <Typography.Title level={5}>备用生图线路</Typography.Title>
      <Alert
        type="warning"
        showIcon
        message="备用线路只会在主线路发生可重试失败时自动使用，普通用户不能选择或传入这些配置。"
        className="config-secure-alert"
      />
      <Form.Item label="启用备用线路" name="backup_image_model_enabled" valuePropName="checked">
        <Switch />
      </Form.Item>
      <Form.Item
        label="备用 Base URL"
        name="backup_image_model_base_url"
        rules={[{ required: true, message: '请输入备用 base URL' }]}
      >
        <Input placeholder="https://grsaiapi.com" />
      </Form.Item>
      <Form.Item label={`备用 API Key (${backupApiKeyStatus})`} name="backup_image_model_api_key">
        <Input.Password placeholder="留空表示保留当前备用 Key" autoComplete="new-password" />
      </Form.Item>
      <Form.Item label="清空备用 API Key" name="backup_image_model_clear_api_key" valuePropName="checked">
        <Switch />
      </Form.Item>
      <Space size={16} wrap className="full-width">
        <Form.Item
          label="Backup model"
          name="backup_image_model_name"
          rules={[{ required: true, message: '请输入备用模型名' }]}
        >
          <Input className="config-input-wide" placeholder="gpt-image-2" />
        </Form.Item>
        <Form.Item
          label="Reply type"
          name="backup_image_model_reply_type"
          rules={[{ required: true, message: '请输入 reply type' }]}
        >
          <Input className="config-input-number" placeholder="json" />
        </Form.Item>
      </Space>
      <Space>
        <Permission permission="configs:update">
          <Button type="primary" loading={submitting} onClick={submit}>保存图像模型</Button>
        </Permission>
        <Permission permission="configs:update">
          <Button onClick={test}>检查配置</Button>
        </Permission>
        <Tag>{apiKeyStatus}</Tag>
        <Tag>{backupApiKeyStatus}</Tag>
      </Space>
    </Form>
  );
}

function ZpayConfigPanel() {
  const [form] = Form.useForm<ZpayFormValues>();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [keyStatus, setKeyStatus] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await configsService.getZpay();
      setKeyStatus(data.key_configured ? data.key_masked || 'configured' : 'not configured');
      form.setFieldsValue({
        ...data,
        key: '',
        supported_pay_types: data.supported_pay_types.join(','),
      });
    } finally {
      setLoading(false);
    }
  }, [form]);

  useEffect(() => {
    queueMicrotask(() => {
      void load();
    });
  }, [load]);

  const submit = async () => {
    const values = await form.validateFields();
    const payTypes = (values.supported_pay_types ?? '')
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean);
    setSubmitting(true);
    try {
      await configsService.updateZpay({
        enabled: values.enabled,
        gateway_url: values.gateway_url,
        site_name: values.site_name,
        pid: values.pid,
        cid: values.cid?.trim() || '',
        alipay_cid: values.alipay_cid?.trim() || '',
        wxpay_cid: values.wxpay_cid?.trim() || '',
        key: values.key?.trim() || undefined,
        sign_type: values.sign_type,
        submit_path: values.submit_path,
        mapi_path: values.mapi_path,
        api_path: values.api_path,
        supported_pay_types: payTypes,
        notify_url: values.notify_url,
        return_url: values.return_url,
      });
      message.success('Zpay 配置已保存');
      await load();
    } finally {
      setSubmitting(false);
    }
  };

  const test = async () => {
    await configsService.testZpay();
    message.success('Zpay 配置检查通过');
  };

  return (
    <Form<ZpayFormValues> form={form} layout="vertical" disabled={loading} className="config-secure-form">
      <Alert
        type="info"
        showIcon
        message="商户 Key 不会返回到前端；留空保存会保留当前 Key。"
        className="config-secure-alert"
      />
      <Form.Item label="启用" name="enabled" valuePropName="checked">
        <Switch />
      </Form.Item>
      <Form.Item label="Gateway URL" name="gateway_url" rules={[{ required: true, message: '请输入 Zpay 网关地址' }]}>
        <Input placeholder="https://zpayz.cn" />
      </Form.Item>
      <Form.Item label="Site Name" name="site_name" rules={[{ required: true, message: '请输入站点名称' }]}>
        <Input placeholder="SuiXin Image" />
      </Form.Item>
      <Space size={16} wrap className="full-width">
        <Form.Item label="PID" name="pid" rules={[{ required: true, message: '请输入商户 PID' }]}>
          <Input className="config-input-wide" />
        </Form.Item>
        <Form.Item label="通用 CID 支付渠道" name="cid">
          <Input className="config-input-wide" placeholder="可填默认渠道 ID；专用渠道为空时使用，留空则随机调用" />
        </Form.Item>
        <Form.Item label="支付宝 CID 支付渠道" name="alipay_cid">
          <Input className="config-input-wide" placeholder="例如：1234 或 1234,5678；仅 type=alipay 时使用" />
        </Form.Item>
        <Form.Item label="微信 CID 支付渠道" name="wxpay_cid">
          <Input className="config-input-wide" placeholder="例如：9012 或 9012,3456；仅 type=wxpay 时使用" />
        </Form.Item>
        <Form.Item label="Sign Type" name="sign_type" rules={[{ required: true, message: '请输入签名类型' }]}>
          <Input className="config-input-number" placeholder="MD5" />
        </Form.Item>
      </Space>
      <Form.Item label={`Merchant Key (${keyStatus})`} name="key">
        <Input.Password placeholder="留空表示保留当前 Key" autoComplete="new-password" />
      </Form.Item>
      <Space size={16} wrap className="full-width">
        <Form.Item label="Submit Path" name="submit_path" rules={[{ required: true, message: '请输入 submit path' }]}>
          <Input className="config-input-wide" placeholder="/submit.php" />
        </Form.Item>
        <Form.Item label="MAPI Path" name="mapi_path" rules={[{ required: true, message: '请输入 mapi path' }]}>
          <Input className="config-input-wide" placeholder="/mapi.php" />
        </Form.Item>
        <Form.Item label="API Path" name="api_path" rules={[{ required: true, message: '请输入 api path' }]}>
          <Input className="config-input-wide" placeholder="/api.php" />
        </Form.Item>
      </Space>
      <Form.Item label="支付类型" name="supported_pay_types" rules={[{ required: true, message: '请输入支付类型' }]}>
        <Input placeholder="alipay,wxpay" />
      </Form.Item>
      <Form.Item label="Notify URL" name="notify_url" rules={[{ required: true, message: '请输入 notify_url' }]}>
        <Input placeholder="https://your-domain.com/v1/billing/zpay/notify" />
      </Form.Item>
      <Form.Item label="Return URL" name="return_url" rules={[{ required: true, message: '请输入 return_url' }]}>
        <Input placeholder="https://your-domain.com/payment/result" />
      </Form.Item>
      <Space>
        <Permission permission="configs:update">
          <Button type="primary" loading={submitting} onClick={submit}>保存 Zpay</Button>
        </Permission>
        <Permission permission="configs:update">
          <Button onClick={test}>检查配置</Button>
        </Permission>
        <Tag>{keyStatus}</Tag>
      </Space>
    </Form>
  );
}
