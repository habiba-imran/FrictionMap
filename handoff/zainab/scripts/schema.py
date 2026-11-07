"""Frozen cross-source roles and collection contract. No models or label synthesis."""
CORE = ['duration_ms','click_count','keypress_count','unique_interacted_elements','validation_error_count','submit_attempt_count','failed_submit_count']
ADVANCED = ['repeat_target_click_count','rapid_click_burst_count','field_revisit_count','input_change_count','scroll_bout_count','scroll_direction_change_count','interaction_gap_p95_ms','idle_gap_proxy_count','idle_gap_proxy_total_ms','hidden_duration_ms','visible_duration_ms','page_backtrack_count']
PREDICTORS = CORE+ADVANCED
EYE_X = CORE[:3]
LABELS = ['difficulty_rating_1_5','difficulty_binary']
META = ['project_id','participant_id','session_id','task_attempt_id','task_id','task_family','variant_id','task_order','study_mode','scenario_id','schema_version','capture_config_version','feature_version','terminal_status','capture_valid','capture_issues','event_count']
FEATURE_COLUMNS = META+PREDICTORS+LABELS
EVENT_COLUMNS = ['schema_version','sdk_version','capture_config_version','project_id','participant_id','session_id','task_attempt_id','event_id','sequence_no','event_type','timestamp','element_key','page_path','metadata','study_mode','scenario_id']
ATTEMPT_COLUMNS = ['project_id','participant_id','session_id','task_attempt_id','task_id','task_family','variant_id','task_order','study_mode','scenario_id','terminal_status','started_at','ended_at','duration_ms','interruption_reason','capture_valid','capture_issues']
RATING_COLUMNS = ['participant_id','session_id','task_attempt_id','study_mode','difficulty_rating_1_5','difficulty_binary','recorded_at']
FIELDS = {'profile.name','profile.email','profile.phone','profile.country','profile.dob','appointment.service','appointment.date','appointment.slot'}
CONTROLS = FIELDS|{'profile.submit','profile.help','appointment.next','appointment.back','appointment.confirm','appointment.help','task.give_up'}
EVENT_META = {'click':{'button'},'keydown':{'repeat'},'focusin':set(),'focusout':set(),'input_change':set(),'scroll':{'container_key','scroll_top','scroll_left'},'visibility_change':{'state'},'task_start':{'visibility'},'task_end':{'status'},'submit_attempt':{'submit_attempt_id','validation_cycle_id'},'submit_result':{'submit_attempt_id','result'},'validation_error':{'validation_cycle_id','rule'},'page_step_change':{'from_step','to_step','direction'}}
TERMINAL = {'completed','failed','timeout','abandoned'}
SCENARIOS = {'smooth','validation','repeated','slow','backtracking','lifecycle'}
RULES = {'required','name_format','email_format','phone_format','country_unavailable','date_format','service_unavailable','date_unavailable','slot_unavailable'}
MODES = ['human','synthetic']
