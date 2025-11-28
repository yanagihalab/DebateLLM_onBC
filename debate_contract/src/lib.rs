// Debate contract for CosmWasm

pub mod error;
pub mod msg;
pub mod state;

#[cfg(not(feature = "library"))]
use cosmwasm_std::entry_point;

use cosmwasm_std::{to_json_binary, Binary, Deps, DepsMut, Env, MessageInfo, Response, StdResult};
use cw2::set_contract_version;

use crate::error::ContractError;
use crate::msg::{ConfigResponse, ExecuteMsg, InstantiateMsg, QueryMsg, TranscriptResponse};
use crate::state::{Config, LogEntry, Role, CONFIG, LOGS, NEXT_IDX};

// version info for migration info
const CONTRACT_NAME: &str = "crates.io:debate-contract";
const CONTRACT_VERSION: &str = env!("CARGO_PKG_VERSION");

const TOTAL_STEPS: u32 = 10;

fn expected_step_name(index: u32) -> Option<&'static str> {
    match index {
        0 => Some("MSG_Initialize_Alfa"),
        1 => Some("MSG_Initialize_Bravo"),
        2 => Some("MSG_Initialize_Charlie"),
        3 => Some("MSG_Debater_Alfa_turn1"),
        4 => Some("MSG_Debater_Bravo_turn1"),
        5 => Some("MSG_Debater_Charlie_turn1"),
        6 => Some("MSG_Debater_Alfa_turn2"),
        7 => Some("MSG_Debater_Bravo_turn2"),
        8 => Some("MSG_Debater_Charlie_turn2"),
        9 => Some("MSG_Summarizer_Delta"),
        _ => None,
    }
}

fn msg_name(msg: &ExecuteMsg) -> &'static str {
    match msg {
        ExecuteMsg::MSG_Initialize_Alfa { .. } => "MSG_Initialize_Alfa",
        ExecuteMsg::MSG_Initialize_Bravo { .. } => "MSG_Initialize_Bravo",
        ExecuteMsg::MSG_Initialize_Charlie { .. } => "MSG_Initialize_Charlie",
        ExecuteMsg::MSG_Debater_Alfa_turn1 { .. } => "MSG_Debater_Alfa_turn1",
        ExecuteMsg::MSG_Debater_Bravo_turn1 { .. } => "MSG_Debater_Bravo_turn1",
        ExecuteMsg::MSG_Debater_Charlie_turn1 { .. } => "MSG_Debater_Charlie_turn1",
        ExecuteMsg::MSG_Debater_Alfa_turn2 { .. } => "MSG_Debater_Alfa_turn2",
        ExecuteMsg::MSG_Debater_Bravo_turn2 { .. } => "MSG_Debater_Bravo_turn2",
        ExecuteMsg::MSG_Debater_Charlie_turn2 { .. } => "MSG_Debater_Charlie_turn2",
        ExecuteMsg::MSG_Summarizer_Delta { .. } => "MSG_Summarizer_Delta",
        ExecuteMsg::Reset {} => "Reset",
    }
}

// Instantiate

#[cfg_attr(not(feature = "library"), entry_point)]
pub fn instantiate(
    deps: DepsMut,
    _env: Env,
    info: MessageInfo,
    msg: InstantiateMsg,
) -> Result<Response, ContractError> {
    let admin_addr = match msg.admin {
        Some(admin_str) => deps.api.addr_validate(&admin_str)?,
        None => info.sender.clone(),
    };

    let cfg = Config {
        admin: admin_addr.clone(),
        alfa: None,
        bravo: None,
        charlie: None,
        delta: None,
    };

    CONFIG.save(deps.storage, &cfg)?;
    NEXT_IDX.save(deps.storage, &0u32)?;

    set_contract_version(deps.storage, CONTRACT_NAME, CONTRACT_VERSION)?;

    Ok(Response::new()
        .add_attribute("action", "instantiate")
        .add_attribute("admin", admin_addr))
}

// Execute

#[cfg_attr(not(feature = "library"), entry_point)]
pub fn execute(
    deps: DepsMut,
    env: Env,
    info: MessageInfo,
    msg: ExecuteMsg,
) -> Result<Response, ContractError> {
    match msg {
        ExecuteMsg::Reset {} => execute_reset(deps, info),
        _ => execute_step(deps, env, info, msg),
    }
}

fn execute_reset(deps: DepsMut, info: MessageInfo) -> Result<Response, ContractError> {
    let mut cfg = CONFIG.load(deps.storage)?;
    if info.sender != cfg.admin {
        return Err(ContractError::Unauthorized {});
    }

    cfg.alfa = None;
    cfg.bravo = None;
    cfg.charlie = None;
    cfg.delta = None;
    CONFIG.save(deps.storage, &cfg)?;

    // reset index
    NEXT_IDX.save(deps.storage, &0u32)?;

    // clear logs (固定 10 ステップ)
    for i in 0..TOTAL_STEPS {
        LOGS.remove(deps.storage, i);
    }

    Ok(Response::new().add_attribute("action", "reset"))
}

fn execute_step(
    deps: DepsMut,
    _env: Env,
    info: MessageInfo,
    msg: ExecuteMsg,
) -> Result<Response, ContractError> {
    let got_name = msg_name(&msg).to_string();
    let mut cfg = CONFIG.load(deps.storage)?;

    // current index
    let current_index = NEXT_IDX.may_load(deps.storage)?.unwrap_or(0u32);

    if current_index >= TOTAL_STEPS {
        return Err(ContractError::SequenceCompleted {});
    }

    let expected = expected_step_name(current_index)
        .ok_or(ContractError::SequenceCompleted {})?
        .to_string();

    if expected != got_name {
        return Err(ContractError::InvalidStep {
            expected,
            got: got_name,
        });
    }

    // authorization & state updates per message
    let content: String;
    let role: Role;
    let turn: u8;

    match msg {
        ExecuteMsg::MSG_Initialize_Alfa { alfa_addr, content: c } => {
            // only admin can set roles
            if info.sender != cfg.admin {
                return Err(ContractError::Unauthorized {});
            }
            let addr = deps.api.addr_validate(&alfa_addr)?;
            cfg.alfa = Some(addr.clone());
            content = c;
            role = Role::Alfa;
            turn = 0;
        }
        ExecuteMsg::MSG_Initialize_Bravo { bravo_addr, content: c } => {
            if info.sender != cfg.admin {
                return Err(ContractError::Unauthorized {});
            }
            let addr = deps.api.addr_validate(&bravo_addr)?;
            cfg.bravo = Some(addr.clone());
            content = c;
            role = Role::Bravo;
            turn = 0;
        }
        ExecuteMsg::MSG_Initialize_Charlie { charlie_addr, content: c } => {
            if info.sender != cfg.admin {
                return Err(ContractError::Unauthorized {});
            }
            let addr = deps.api.addr_validate(&charlie_addr)?;
            cfg.charlie = Some(addr.clone());
            content = c;
            role = Role::Charlie;
            turn = 0;
        }
        ExecuteMsg::MSG_Debater_Alfa_turn1 { content: c } => {
            let addr = cfg
                .alfa
                .clone()
                .ok_or_else(|| ContractError::RoleNotConfigured("alfa".to_string()))?;
            if info.sender != addr {
                return Err(ContractError::Unauthorized {});
            }
            content = c;
            role = Role::Alfa;
            turn = 1;
        }
        ExecuteMsg::MSG_Debater_Bravo_turn1 { content: c } => {
            let addr = cfg
                .bravo
                .clone()
                .ok_or_else(|| ContractError::RoleNotConfigured("bravo".to_string()))?;
            if info.sender != addr {
                return Err(ContractError::Unauthorized {});
            }
            content = c;
            role = Role::Bravo;
            turn = 1;
        }
        ExecuteMsg::MSG_Debater_Charlie_turn1 { content: c } => {
            let addr = cfg
                .charlie
                .clone()
                .ok_or_else(|| ContractError::RoleNotConfigured("charlie".to_string()))?;
            if info.sender != addr {
                return Err(ContractError::Unauthorized {});
            }
            content = c;
            role = Role::Charlie;
            turn = 1;
        }
        ExecuteMsg::MSG_Debater_Alfa_turn2 { content: c } => {
            let addr = cfg
                .alfa
                .clone()
                .ok_or_else(|| ContractError::RoleNotConfigured("alfa".to_string()))?;
            if info.sender != addr {
                return Err(ContractError::Unauthorized {});
            }
            content = c;
            role = Role::Alfa;
            turn = 2;
        }
        ExecuteMsg::MSG_Debater_Bravo_turn2 { content: c } => {
            let addr = cfg
                .bravo
                .clone()
                .ok_or_else(|| ContractError::RoleNotConfigured("bravo".to_string()))?;
            if info.sender != addr {
                return Err(ContractError::Unauthorized {});
            }
            content = c;
            role = Role::Bravo;
            turn = 2;
        }
        ExecuteMsg::MSG_Debater_Charlie_turn2 { content: c } => {
            let addr = cfg
                .charlie
                .clone()
                .ok_or_else(|| ContractError::RoleNotConfigured("charlie".to_string()))?;
            if info.sender != addr {
                return Err(ContractError::Unauthorized {});
            }
            content = c;
            role = Role::Charlie;
            turn = 2;
        }
        ExecuteMsg::MSG_Summarizer_Delta { delta_addr, content: c } => {
            // delta アドレスが未設定ならここで設定可能（admin とは別）
            let delta = match (&cfg.delta, delta_addr) {
                (Some(existing), None) => existing.clone(),
                (_, Some(d_str)) => deps.api.addr_validate(&d_str)?,
                (None, None) => {
                    return Err(ContractError::RoleNotConfigured(
                        "delta (no address provided)".to_string(),
                    ))
                }
            };
            // 呼び出し元が delta であること
            if info.sender != delta {
                return Err(ContractError::Unauthorized {});
            }
            cfg.delta = Some(delta.clone());
            content = c;
            role = Role::Delta;
            turn = 3;
        }
        ExecuteMsg::Reset {} => unreachable!(), // ここには来ない
    }

    // 保存
    CONFIG.save(deps.storage, &cfg)?;

    let entry = LogEntry {
        index: current_index,
        role: role.clone(),
        sender: info.sender.clone(),
        content: content.clone(),
        turn,
    };
    LOGS.save(deps.storage, current_index, &entry)?;

    NEXT_IDX.save(deps.storage, &(current_index + 1))?;

    Ok(Response::new()
        .add_attribute("action", "execute_step")
        .add_attribute("step", got_name)
        .add_attribute("index", current_index.to_string())
        .add_attribute("role", format!("{:?}", role)))
}

// Query

#[cfg_attr(not(feature = "library"), entry_point)]
pub fn query(deps: Deps, _env: Env, msg: QueryMsg) -> StdResult<Binary> {
    match msg {
        QueryMsg::GetConfig {} => query_config(deps),
        QueryMsg::GetTranscript { start, limit } => query_transcript(deps, start, limit),
    }
}

fn query_config(deps: Deps) -> StdResult<Binary> {
    let cfg = CONFIG.load(deps.storage)?;
    let next_index = NEXT_IDX.may_load(deps.storage)?.unwrap_or(0u32);

    let resp = ConfigResponse {
        admin: cfg.admin.to_string(),
        alfa: cfg.alfa.map(|a| a.to_string()),
        bravo: cfg.bravo.map(|a| a.to_string()),
        charlie: cfg.charlie.map(|a| a.to_string()),
        delta: cfg.delta.map(|a| a.to_string()),
        next_index,
    };

    to_json_binary(&resp)
}

fn query_transcript(deps: Deps, start: Option<u32>, limit: Option<u32>) -> StdResult<Binary> {
    let start = start.unwrap_or(0);
    let limit = limit.unwrap_or(50).min(100);

    let next_index = NEXT_IDX.may_load(deps.storage)?.unwrap_or(0u32);
    let end = std::cmp::min(next_index, start.saturating_add(limit));

    let mut entries: Vec<LogEntry> = Vec::new();
    for idx in start..end {
        if let Some(entry) = LOGS.may_load(deps.storage, idx)? {
            entries.push(entry);
        }
    }

    let resp = TranscriptResponse { entries };
    to_json_binary(&resp)
}
