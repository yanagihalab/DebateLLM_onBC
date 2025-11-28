use cosmwasm_std::Addr;
use cw_storage_plus::{Item, Map};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub enum Role {
    Alfa,
    Bravo,
    Charlie,
    Delta,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub struct Config {
    pub admin: Addr,
    pub alfa: Option<Addr>,
    pub bravo: Option<Addr>,
    pub charlie: Option<Addr>,
    pub delta: Option<Addr>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, JsonSchema)]
pub struct LogEntry {
    pub index: u32,
    pub role: Role,
    pub sender: Addr,
    pub content: String,
    pub turn: u8,
}

pub const CONFIG: Item<Config> = Item::new("config");
pub const NEXT_IDX: Item<u32> = Item::new("next_idx");
pub const LOGS: Map<u32, LogEntry> = Map::new("logs"); // index -> LogEntry
