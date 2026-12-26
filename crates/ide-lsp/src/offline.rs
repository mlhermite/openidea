//! Keeps language servers from downloading on their own: schemas, type packages, vulnerability
//! data. Applied last, after every other source of a server's configuration.

use ide_language::LanguageServerConfig;
use serde_json::{Map, Value, json};

pub(crate) fn configure(cfg: &mut LanguageServerConfig) {
    match cfg.name.as_str() {
        "vscode-json-language-server" => {
            // The server hands every other URL, a file's own `$schema` too, to the client, which refuses it.
            set_option(cfg, "handledSchemaProtocols", toml::Value::Array(vec![toml::Value::from("file")]));
            if let Some(schemas) = section(cfg, "json").get_mut("schemas").and_then(Value::as_array_mut) {
                schemas.retain(|s| s.get("schema").is_some() || !s["url"].as_str().is_some_and(is_remote));
            }
        }
        "yaml-language-server" => {
            let yaml = section(cfg, "yaml");
            yaml.insert("schemaStore".into(), json!({ "enable": false }));
            if let Some(schemas) = yaml.get_mut("schemas").and_then(Value::as_object_mut) {
                schemas.retain(|url, _| !is_remote(url));
            }
        }
        "lemminx" => {
            section(cfg, "xml").insert("downloadExternalResources".into(), json!({ "enabled": false }));
        }
        "taplo" => {
            section(cfg, "evenBetterToml").insert("schema".into(), json!({ "enabled": false, "catalogs": [] }));
        }
        // Its embedded yaml-language-server downloads the Kubernetes schemas.
        "helm-ls" => {
            section(cfg, "helm-ls").insert("yamlls".into(), json!({ "enabled": false }));
        }
        "gopls" => set_option(cfg, "vulncheck", toml::Value::from("Off")),
        "typescript-language-server" => {
            set_option(cfg, "disableAutomaticTypingAcquisition", toml::Value::Boolean(true))
        }
        "vtsls" => {
            section(cfg, "typescript").insert("disableAutomaticTypeAcquisition".into(), Value::Bool(true));
        }
        _ => {}
    }
}

fn is_remote(url: &str) -> bool {
    url.starts_with("http://") || url.starts_with("https://")
}

/// `settings.<name>` as an object, created where it is missing.
fn section<'a>(cfg: &'a mut LanguageServerConfig, name: &str) -> &'a mut Map<String, Value> {
    object(object(cfg.settings.get_or_insert(Value::Null)).entry(name).or_insert(Value::Null))
}

fn object(value: &mut Value) -> &mut Map<String, Value> {
    if !value.is_object() {
        *value = Value::Object(Map::new());
    }
    value.as_object_mut().expect("an object")
}

fn set_option(cfg: &mut LanguageServerConfig, key: &str, value: toml::Value) {
    let options = cfg.initialization_options.get_or_insert_with(|| toml::Value::Table(toml::Table::new()));
    if let Some(table) = options.as_table_mut() {
        table.insert(key.into(), value);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use ide_language::LanguageRegistry;

    fn configured(language: &str, name: &str) -> LanguageServerConfig {
        let registry = LanguageRegistry::load(None).unwrap();
        let language = registry.get(&ide_core::LanguageId::new(language)).expect("language");
        let mut cfg = language.language_servers.iter().find(|s| s.name == name).expect("server").clone();
        configure(&mut cfg);
        cfg
    }

    #[test]
    fn json_and_yaml_schemas_are_not_downloaded() {
        for language in ["json", "jsonc"] {
            let cfg = configured(language, "vscode-json-language-server");
            assert_eq!(cfg.initialization_options.unwrap()["handledSchemaProtocols"][0].as_str(), Some("file"));
            assert!(!cfg.settings.unwrap().to_string().contains("\"url\":\"http"), "{language}");
        }
        let cfg = configured("yaml", "yaml-language-server");
        let yaml = &cfg.settings.unwrap()["yaml"];
        assert_eq!(yaml["schemaStore"]["enable"], false);
        assert!(yaml["schemas"].as_object().unwrap().is_empty());
    }

    #[test]
    fn inline_schemas_and_other_options_stay() {
        let cfg = configured("jsonc", "vscode-json-language-server");
        assert_eq!(cfg.initialization_options.unwrap()["provideFormatter"].as_bool(), Some(true));
        let schemas = cfg.settings.unwrap()["json"]["schemas"].as_array().unwrap().clone();
        assert!(schemas.iter().any(|s| s["fileMatch"][0] == "*.asmdef"));
    }

    #[test]
    fn other_servers_do_not_download_either() {
        assert_eq!(
            configured("xml", "lemminx").settings.unwrap()["xml"]["downloadExternalResources"]["enabled"],
            false
        );
        assert_eq!(configured("toml", "taplo").settings.unwrap()["evenBetterToml"]["schema"]["enabled"], false);
        let go = configured("go", "gopls").initialization_options.unwrap();
        assert_eq!(go["vulncheck"].as_str(), Some("Off"));
        assert_eq!(go["semanticTokens"].as_bool(), Some(true));
        // What the server is told: its settings merged over its initialization options.
        let ts = crate::handler::all_settings(&configured("typescript", "vtsls"));
        assert_eq!(ts["typescript"]["disableAutomaticTypeAcquisition"], true);
        assert!(ts["typescript"]["preferences"].is_object());
    }
}
