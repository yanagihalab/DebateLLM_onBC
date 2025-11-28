use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use crate::state::{LogEntry, Role};

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub struct InstantiateMsg {
    /// 省略時はデプロイ送信者を admin とします
    pub admin: Option<String>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum QueryMsg {
    /// 現在のロール割当と admin を返す
    GetConfig {},
    /// 議事録の一部/全部を返す（start: 既定0, limit: 既定50, 最大100）
    GetTranscript { start: Option<u32>, limit: Option<u32> },
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub struct ConfigResponse {
    pub admin: String,
    pub alfa: Option<String>,
    pub bravo: Option<String>,
    pub charlie: Option<String>,
    pub delta: Option<String>,
    pub next_index: u32,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub struct TranscriptResponse {
    pub entries: Vec<LogEntry>,
}

/// Execute メッセージ:
/// JSON でのキーを依頼どおり**厳密に一致**させるため、各 variant に `rename` を付与します。
#[allow(non_camel_case_types)]
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub enum ExecuteMsg {
    #[serde(rename = "MSG_Initialize_Alfa")]
    MSG_Initialize_Alfa { alfa_addr: String, content: String },

    #[serde(rename = "MSG_Initialize_Bravo")]
    MSG_Initialize_Bravo { bravo_addr: String, content: String },

    #[serde(rename = "MSG_Initialize_Charlie")]
    MSG_Initialize_Charlie { charlie_addr: String, content: String },

    #[serde(rename = "MSG_Debater_Alfa_turn1")]
    MSG_Debater_Alfa_turn1 { content: String },

    #[serde(rename = "MSG_Debater_Bravo_turn1")]
    MSG_Debater_Bravo_turn1 { content: String },

    #[serde(rename = "MSG_Debater_Charlie_turn1")]
    MSG_Debater_Charlie_turn1 { content: String },

    #[serde(rename = "MSG_Debater_Alfa_turn2")]
    MSG_Debater_Alfa_turn2 { content: String },

    #[serde(rename = "MSG_Debater_Bravo_turn2")]
    MSG_Debater_Bravo_turn2 { content: String },

    #[serde(rename = "MSG_Debater_Charlie_turn2")]
    MSG_Debater_Charlie_turn2 { content: String },

    #[serde(rename = "MSG_Summarizer_Delta")]
    MSG_Summarizer_Delta { delta_addr: Option<String>, content: String },

    /// admin 専用：全リセット
    Reset {},
}

/// どのステップで誰が話すかのヘルパ（UIなどで使う想定）
#[allow(dead_code)]
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub struct StepSpec {
    pub step_index: u32,
    pub step_name: String,
    pub role: Role,
    pub turn: u8,
}
