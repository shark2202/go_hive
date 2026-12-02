## skills (Python 侧: 19 文件 / 5004 行)
Go 对应。parity 链接 41 条。

### 已声明的符号级对应: 共 41 条, 前 45
  manager.py::SkillsManager.start_watching  ->  internal/pipeline/skill_watcher.go:16
  manager.py::_apply_overrides  ->  internal/colony/skills_surface_test.go:390
  manager.py::SkillDiscovery  ->  internal/colony/skills_surface_test.go:516
  manager.py::_apply_overrides  ->  internal/colony/skills_surface.go:10
  manager.py::_watch_loop  ->  internal/server/skills_watcher.go:15
  manager.py::SkillsManager.reload  ->  internal/skills/manager_test.go:310
  tool_gating.py::augment_catalog_for_tools  ->  internal/server/chat_queen_prompt_test.go:141
  tool_gating.py::augment_catalog_for_tools  ->  internal/queen/static_prompt_test.go:154
  tool_gating.py::(file-level)  ->  hive/skills.go:93
  live_reload.py::ManagerReloadAdapter  ->  internal/cli/loader_reminders.go:18
  live_reload.py::ManagerReloadAdapter  ->  internal/cli/loader_reminders_test.go:100
  cli.py::register_skill_commands  ->  internal/cli/usage_error_shape_test.go:5
  cli.py::(file-level)  ->  internal/cli/skill.go:3
  cli.py::register_skill_commands  ->  internal/cli/skill.go:71
  cli.py::cmd_skill_list  ->  internal/cli/skill.go:281
  cli.py::cmd_skill_install  ->  internal/cli/skill.go:333
  cli.py::_install_pack  ->  internal/cli/skill.go:417
  cli.py::cmd_skill_remove  ->  internal/cli/skill.go:466
  cli.py::cmd_skill_info  ->  internal/cli/skill.go:498
  cli.py::cmd_skill_init  ->  internal/cli/skill.go:655
  cli.py::cmd_skill_validate  ->  internal/cli/skill.go:702
  cli.py::cmd_skill_doctor  ->  internal/cli/skill.go:750
  cli.py::cmd_skill_update  ->  internal/cli/skill.go:864
  cli.py::cmd_skill_search  ->  internal/cli/skill.go:978
  cli.py::cmd_skill_fork  ->  internal/cli/skill.go:1029
  cli.py::cmd_skill_test  ->  internal/cli/skill.go:1088
  cli.py::cmd_skill_trust  ->  internal/cli/skill.go:1401
  cli.py::_derive_name_from_url  ->  internal/cli/skill.go:1439
  cli.py::_doctor_skill_file  ->  internal/cli/skill.go:1447
  cli.py::_prompt_yes_no  ->  internal/cli/skill.go:1560
  discovery.py::SkillDiscovery  ->  internal/skills/discovery.go:3
  discovery.py::SkillDiscovery._find_skill_files  ->  internal/skills/skill_discovery_contract_test.go:258
  discovery.py::SkillDiscovery.discover  ->  hive/skills.go:17
  overrides.py::OverrideEntry.to_dict  ->  internal/skills/overrides_test.go:164
  parser.py::ParsedSkill  ->  hive/skills.go:11
  parser.py::parse_skill_md  ->  hive/skills.go:33
  catalog.py::SkillCatalog  ->  hive/skills.go:41
  catalog.py::SkillCatalog  ->  hive/skills.go:48
  catalog.py::SkillCatalog.get  ->  hive/skills.go:55
  catalog.py::SkillCatalog.skill_count  ->  hive/skills.go:69
  catalog.py::SkillCatalog.to_prompt  ->  hive/skills.go:80

### 无 parity 链接的符号: 共 138 个, 最值得核的前 30 个
  method skills_catalog_prompt_for_phase:414
  method enumerate_skills_with_source:293
  class ProjectTrustClassification:147
  def maybe_show_install_notice:60
  method build_protocols_prompt:119
  method get_default_overrides:55
  def install_from_registry:154
  method skills_catalog_prompt:410
  def validate_description:73
  class ProjectTrustDetector:153
  class DefaultSkillManager:68
  method scanned_directories:90
  def live_skill_runtimes:39
  class SkillsManagerConfig:37
  def validate_skill_name:59
  class DefaultSkillConfig:15
  method is_default_enabled:46
  method active_skill_names:205
  def reload_live_skills:72
  class SkillOverrideStore:123
  method log_active_skills:158
  method effective_enabled:226
  method allowlisted_dirs:88
  def pending_requests:49
  def install_from_git:77
  method from_precomputed:112
  method protocols_prompt:427
  method allowlisted_dirs:432
  class TrustedRepoEntry:52
  class TrustedRepoStore:58
  其余: catalog.py×6, config.py×3, defaults.py×2, discovery.py×6, install_requests.py×8, installer.py×7, live_reload.py×3, manager.py×10, models.py×3, overrides.py×13, parser.py×1, registry.py×13, skill_errors.py×3, skill_writer.py×7, tool_gating.py×1, trust.py×20, validator.py×2