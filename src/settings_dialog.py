"""
设置对话框
配置 API 端点、密钥、模型、翻译语言等
"""

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QFrame, QTabWidget, QWidget,
    QSlider, QCheckBox, QSpinBox, QMessageBox,
    QApplication, QGroupBox
)

from .config import AppConfig, LLMConfig, TranslationConfig, UIConfig, save_config


class SettingsDialog(QDialog):
    """设置对话框"""

    def __init__(self, config: AppConfig, translator, parent=None):
        super().__init__(parent)
        self.config = config
        self.translator = translator
        self._setup_ui()
        self._load_config()

    def _setup_ui(self):
        """初始化界面"""
        self.setWindowTitle("即时翻译 - 设置")
        self.setFixedSize(520, 760)
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint)

        self.setStyleSheet("""
            QDialog {
                background: #1e1e2e;
            }
            QLabel {
                color: #cdd6f4;
                font-family: "Microsoft YaHei";
            }
            QLineEdit, QComboBox {
                background: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 6px;y
                padding: 8px 12px;
                font-size: 13px;
                font-family: "Microsoft YaHei";
                min-height: 20px;
            }
            QSpinBox {
                background: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 6px;
                padding: 8px 4px 8px 12px;
                font-size: 13px;
                font-family: "Microsoft YaHei";
                min-height: 20px;
            }
            QSpinBox::up-button, QSpinBox::down-button {
                background: #45475a;
                border: none;
                width: 20px;
                margin: 0 2px;
            }
            QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                background: #4FC3F7;
            }
            QSpinBox::up-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-bottom: 6px solid #cdd6f4;
            }
            QSpinBox::down-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 6px solid #cdd6f4;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border-color: #4FC3F7;
            }
            QComboBox::drop-down {
                border: none;
                padding-right: 8px;
            }
            QComboBox QAbstractItemView {
                background: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                selection-background-color: #45475a;
            }
            QTabWidget::pane {
                border: 1px solid #45475a;
                border-radius: 8px;
                background: #1e1e2e;
            }
            QTabBar::tab {
                background: #313244;
                color: #a6adc8;
                padding: 10px 20px;
                margin-right: 2px;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                font-family: "Microsoft YaHei";
            }
            QTabBar::tab:selected {
                background: #45475a;
                color: #4FC3F7;
            }
            QGroupBox {
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 16px;
                font-family: "Microsoft YaHei";
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
            }
            QCheckBox {
                color: #cdd6f4;
                font-family: "Microsoft YaHei";
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # 标题
        title = QLabel("⚙️ 设置")
        title.setFont(QFont("Microsoft YaHei", 18, QFont.Weight.Bold))
        title.setStyleSheet("color: #4FC3F7;")
        layout.addWidget(title)

        # 选项卡
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # === 翻译模型 选项卡 ===
        model_tab = QWidget()
        model_layout = QVBoxLayout(model_tab)
        model_layout.setSpacing(16)

        # 服务商选择
        provider_group = QGroupBox("翻译服务")
        provider_layout = QVBoxLayout(provider_group)
        provider_layout.setSpacing(14)
        provider_layout.setContentsMargins(16, 16, 16, 16)

        # 服务商行
        row1 = QHBoxLayout()
        lb_provider = QLabel("服务商:")
        lb_provider.setFixedWidth(80)
        self.provider_combo = QComboBox()
        self.provider_combo.addItems([
            "OpenAI (GPT-4o / GPT-4o-mini)",
            "DeepSeek",
            "通义千问 (Qwen)",
            "Ollama (本地)",
            "自定义 OpenAI 兼容 API"
        ])
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        row1.addWidget(lb_provider)
        row1.addWidget(self.provider_combo, 1)
        provider_layout.addLayout(row1)

        # API 地址行
        row2 = QHBoxLayout()
        lb_base = QLabel("API 地址:")
        lb_base.setFixedWidth(80)
        self.api_base_edit = QLineEdit()
        self.api_base_edit.setPlaceholderText("https://api.openai.com/v1")
        row2.addWidget(lb_base)
        row2.addWidget(self.api_base_edit, 1)
        provider_layout.addLayout(row2)

        # API Key 行（带显示/隐藏按钮）
        row3 = QHBoxLayout()
        lb_key = QLabel("API Key:")
        lb_key.setFixedWidth(80)
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        row3.addWidget(lb_key)
        row3.addWidget(self.api_key_edit, 1)

        # 显示/隐藏密码按钮，放在 API Key 行右侧
        toggle_key_btn = QPushButton("👁")
        toggle_key_btn.setFixedSize(32, 38)
        toggle_key_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #6c7086;
                font-size: 16px;
            }
            QPushButton:hover { color: #cdd6f4; }
        """)
        toggle_key_btn.setCheckable(True)
        toggle_key_btn.toggled.connect(lambda checked:
            self.api_key_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        row3.addWidget(toggle_key_btn)
        provider_layout.addLayout(row3)

        # API Secret 行
        row4 = QHBoxLayout()
        lb_secret = QLabel("API Secret:")
        lb_secret.setFixedWidth(80)
        self.api_secret_edit = QLineEdit()
        self.api_secret_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_secret_edit.setPlaceholderText("留空则不需要（仅 MaaS 平台需填写）")
        row4.addWidget(lb_secret)
        row4.addWidget(self.api_secret_edit, 1)
        provider_layout.addLayout(row4)

        # 模型名称行（带测试连接按钮）
        row5 = QHBoxLayout()
        lb_model = QLabel("模型名称:")
        lb_model.setFixedWidth(80)
        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("gpt-4o")
        row5.addWidget(lb_model)
        row5.addWidget(self.model_edit, 1)

        # 测试连接按钮，放在模型名称行右侧
        test_btn = QPushButton("🔗 测试")
        test_btn.setFixedSize(70, 38)
        test_btn.setStyleSheet(
            self._btn_style("#4FC3F7") + """
            QPushButton {
                border: 1px solid #45475a;
                border-radius: 6px;
                padding: 8px 12px;
                margin-left: 8px;
            }
        """)
        test_btn.clicked.connect(self._test_connection)
        row5.addWidget(test_btn)
        provider_layout.addLayout(row5)

        # 测试结果标签
        self.test_result_label = QLabel("")
        self.test_result_label.setStyleSheet("font-size: 12px;")
        self.test_result_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        provider_layout.addWidget(self.test_result_label)

        model_layout.addWidget(provider_group)

        # 高级设置
        advanced_group = QGroupBox("高级设置")
        advanced_layout = QVBoxLayout(advanced_group)
        advanced_layout.setSpacing(14)
        advanced_layout.setContentsMargins(16, 16, 16, 16)

        # Temperature 行
        row_t1 = QHBoxLayout()
        lb_temp = QLabel("Temperature:")
        lb_temp.setFixedWidth(80)
        self.temperature_spin = QSpinBox()
        self.temperature_spin.setRange(0, 100)
        self.temperature_spin.setValue(30)
        self.temperature_spin.setSuffix(" (×0.01)")
        row_t1.addWidget(lb_temp)
        row_t1.addWidget(self.temperature_spin, 1)
        advanced_layout.addLayout(row_t1)

        # 最大 Tokens 行
        row_t2 = QHBoxLayout()
        lb_tokens = QLabel("最大 Tokens:")
        lb_tokens.setFixedWidth(80)
        self.max_tokens_spin = QSpinBox()
        self.max_tokens_spin.setRange(100, 8000)
        self.max_tokens_spin.setValue(2000)
        self.max_tokens_spin.setSingleStep(100)
        row_t2.addWidget(lb_tokens)
        row_t2.addWidget(self.max_tokens_spin, 1)
        advanced_layout.addLayout(row_t2)

        # 超时时间行
        row_t3 = QHBoxLayout()
        lb_timeout = QLabel("超时时间:")
        lb_timeout.setFixedWidth(80)
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(5, 120)
        self.timeout_spin.setValue(30)
        self.timeout_spin.setSuffix(" 秒")
        row_t3.addWidget(lb_timeout)
        row_t3.addWidget(self.timeout_spin, 1)
        advanced_layout.addLayout(row_t3)

        model_layout.addWidget(advanced_group)
        model_layout.addStretch()

        tabs.addTab(model_tab, "🤖 翻译模型")

        # === 翻译设置 选项卡 ===
        trans_tab = QWidget()
        trans_layout = QVBoxLayout(trans_tab)
        trans_layout.setSpacing(16)

        trans_group = QGroupBox("翻译偏好")
        trans_form = QVBoxLayout(trans_group)
        trans_form.setSpacing(14)
        trans_form.setContentsMargins(16, 16, 16, 16)

        # 源语言行
        row_sl = QHBoxLayout()
        lb_src = QLabel("源语言:")
        lb_src.setFixedWidth(80)
        self.source_lang_combo = QComboBox()
        self.source_lang_combo.setEditable(True)
        self.source_lang_combo.addItems([
            "auto", "中文", "English", "日本語", "한국어", "Français", "Deutsch", "Español"
        ])
        row_sl.addWidget(lb_src)
        row_sl.addWidget(self.source_lang_combo, 1)
        trans_form.addLayout(row_sl)

        # 目标语言行
        row_tl = QHBoxLayout()
        lb_tgt = QLabel("目标语言:")
        lb_tgt.setFixedWidth(80)
        self.target_lang_combo = QComboBox()
        self.target_lang_combo.setEditable(True)
        self.target_lang_combo.addItems([
            "中文", "English", "日本語", "한국어", "Français", "Deutsch", "Español"
        ])
        row_tl.addWidget(lb_tgt)
        row_tl.addWidget(self.target_lang_combo, 1)
        trans_form.addLayout(row_tl)

        # 提示词模板行
        row_prompt = QHBoxLayout()
        lb_prompt = QLabel("提示词模板:")
        lb_prompt.setFixedWidth(80)
        self.prompt_edit = QLineEdit()
        self.prompt_edit.setPlaceholderText("自定义翻译提示词...")
        row_prompt.addWidget(lb_prompt)
        row_prompt.addWidget(self.prompt_edit, 1)
        trans_form.addLayout(row_prompt)

        trans_layout.addWidget(trans_group)
        trans_layout.addStretch()

        tabs.addTab(trans_tab, "🌍 翻译设置")

        # === 界面设置 选项卡 ===
        ui_tab = QWidget()
        ui_layout = QVBoxLayout(ui_tab)
        ui_layout.setSpacing(16)

        ui_group = QGroupBox("悬浮球")
        ui_form = QVBoxLayout(ui_group)
        ui_form.setSpacing(14)
        ui_form.setContentsMargins(16, 16, 16, 16)

        # 大小行
        row_bs = QHBoxLayout()
        lb_bs = QLabel("大小:")
        lb_bs.setFixedWidth(80)
        self.ball_size_spin = QSpinBox()
        self.ball_size_spin.setRange(32, 80)
        self.ball_size_spin.setValue(52)
        row_bs.addWidget(lb_bs)
        row_bs.addWidget(self.ball_size_spin, 1)
        ui_form.addLayout(row_bs)

        # 透明度行
        row_bo = QHBoxLayout()
        lb_bo = QLabel("透明度:")
        lb_bo.setFixedWidth(80)
        self.ball_opacity_spin = QSpinBox()
        self.ball_opacity_spin.setRange(30, 100)
        self.ball_opacity_spin.setValue(85)
        self.ball_opacity_spin.setSuffix(" %")
        row_bo.addWidget(lb_bo)
        row_bo.addWidget(self.ball_opacity_spin, 1)
        ui_form.addLayout(row_bo)

        # 复选框行
        self.startup_check = QCheckBox("开机自动启动")
        ui_form.addWidget(self.startup_check)

        self.minimize_check = QCheckBox("关闭时最小化到托盘")
        self.minimize_check.setChecked(True)
        ui_form.addWidget(self.minimize_check)

        ui_layout.addWidget(ui_group)
        ui_layout.addStretch()

        tabs.addTab(ui_tab, "🎨 界面")

        # === 底部按钮 ===
        btn_bar = QHBoxLayout()
        btn_bar.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setStyleSheet(self._btn_style("#6c7086"))
        cancel_btn.clicked.connect(self.reject)
        btn_bar.addWidget(cancel_btn)

        save_btn = QPushButton("💾 保存设置")
        save_btn.setStyleSheet(self._btn_style("#4FC3F7"))
        save_btn.clicked.connect(self._save_settings)
        btn_bar.addWidget(save_btn)

        layout.addLayout(btn_bar)

    def _btn_style(self, color: str) -> str:
        """按钮样式"""
        return f"""
            QPushButton {{
                background: rgba(49, 50, 68, 180);
                color: {color};
                border: 1px solid #45475a;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 13px;
                font-family: "Microsoft YaHei";
                min-width: 80px;
            }}
            QPushButton:hover {{
                background: rgba(49, 50, 68, 240);
                border-color: {color};
            }}
        """

    def _on_provider_changed(self, index: int):
        """服务商切换时更新默认值"""
        defaults = {
            0: ("https://api.openai.com/v1", "gpt-4o", "openai"),
            1: ("https://api.deepseek.com/v1", "deepseek-chat", "openai"),
            2: ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-vl-plus", "openai"),
            3: ("http://localhost:11434", "llava", "ollama"),
            4: ("", "", "openai"),
        }
        if index in defaults:
            base, model, provider = defaults[index]
            if not self.api_base_edit.text() or self.api_base_edit.text() in [
                v[0] for k, v in defaults.items() if k != index
            ]:
                self.api_base_edit.setText(base)
            if not self.model_edit.text() or self.model_edit.text() in [
                v[1] for k, v in defaults.items() if k != index
            ]:
                self.model_edit.setText(model)

    def _load_config(self):
        """加载当前配置到界面"""
        llm = self.config.llm
        trans = self.config.translation
        ui = self.config.ui

        # 服务商
        provider_map = {"openai": 0, "ollama": 3, "custom": 4}
        # 检查 API base 来判断
        if "deepseek" in llm.api_base:
            self.provider_combo.setCurrentIndex(1)
        elif "dashscope" in llm.api_base or "aliyuncs" in llm.api_base:
            self.provider_combo.setCurrentIndex(2)
        elif llm.provider == "ollama":
            self.provider_combo.setCurrentIndex(3)
        else:
            self.provider_combo.setCurrentIndex(0)

        self.api_base_edit.setText(llm.api_base)
        self.api_key_edit.setText(llm.api_key)
        self.api_secret_edit.setText(llm.api_secret)
        self.model_edit.setText(llm.model)
        self.temperature_spin.setValue(int(llm.temperature * 100))
        self.max_tokens_spin.setValue(llm.max_tokens)
        self.timeout_spin.setValue(llm.timeout)

        # 翻译设置
        idx = self.source_lang_combo.findText(trans.source_lang)
        if idx >= 0:
            self.source_lang_combo.setCurrentIndex(idx)
        else:
            self.source_lang_combo.setCurrentText(trans.source_lang)

        idx = self.target_lang_combo.findText(trans.target_lang)
        if idx >= 0:
            self.target_lang_combo.setCurrentIndex(idx)
        else:
            self.target_lang_combo.setCurrentText(trans.target_lang)

        self.prompt_edit.setText(trans.prompt_template)

        # UI 设置
        self.ball_size_spin.setValue(ui.ball_size)
        self.ball_opacity_spin.setValue(int(ui.ball_opacity * 100))
        self.startup_check.setChecked(ui.show_on_startup)
        self.minimize_check.setChecked(ui.minimize_to_tray)

    def _save_settings(self):
        """保存设置"""
        # 确定 provider
        provider_map = {0: "openai", 1: "openai", 2: "openai", 3: "ollama", 4: "custom"}

        self.config.llm = LLMConfig(
            provider=provider_map.get(self.provider_combo.currentIndex(), "openai"),
            api_base=self.api_base_edit.text().strip(),
            api_key=self.api_key_edit.text().strip(),
            api_secret=self.api_secret_edit.text().strip(),
            model=self.model_edit.text().strip(),
            temperature=self.temperature_spin.value() / 100.0,
            max_tokens=self.max_tokens_spin.value(),
            timeout=self.timeout_spin.value()
        )

        self.config.translation = TranslationConfig(
            source_lang=self.source_lang_combo.currentText(),
            target_lang=self.target_lang_combo.currentText(),
            prompt_template=self.prompt_edit.text().strip() or self.config.translation.prompt_template
        )

        self.config.ui = UIConfig(
            ball_size=self.ball_size_spin.value(),
            ball_opacity=self.ball_opacity_spin.value() / 100.0,
            show_on_startup=self.startup_check.isChecked(),
            minimize_to_tray=self.minimize_check.isChecked()
        )

        save_config(self.config)

        # 更新翻译器配置
        if self.translator:
            self.translator.update_config(self.config)

        QMessageBox.information(self, "保存成功", "设置已保存 ✓")

    def _test_connection(self):
        """测试 API 连接"""
        if not self.translator:
            return

        # 临时更新配置用于测试
        provider_map = {0: "openai", 1: "openai", 2: "openai", 3: "ollama", 4: "custom"}
        temp_config = AppConfig(
            llm=LLMConfig(
                provider=provider_map.get(self.provider_combo.currentIndex(), "openai"),
                api_base=self.api_base_edit.text().strip(),
                api_key=self.api_key_edit.text().strip(),
                api_secret=self.api_secret_edit.text().strip(),
                model=self.model_edit.text().strip(),
                timeout=self.timeout_spin.value()
            )
        )
        self.translator.update_config(temp_config)

        success, msg = self.translator.test_connection()
        if success:
            self.test_result_label.setStyleSheet("color: #A6E3A1; font-size: 12px;")
            self.test_result_label.setText(f"✅ {msg}")
        else:
            self.test_result_label.setStyleSheet("color: #f38ba8; font-size: 12px;")
            self.test_result_label.setText(f"❌ {msg}")

        # 恢复原配置
        self.translator.update_config(self.config)
