CREATE TABLE `live_track_m` (
    `live_track_id` INTEGER NOT NULL,
    `name` TEXT NOT NULL,
    `name_en` TEXT,
    `name_kana` TEXT NOT NULL,
    `name_kana_en` TEXT,
    `title_asset` TEXT NOT NULL,
    `title_asset_en` TEXT,
    `sound_asset` TEXT NOT NULL,
    `member_category` INTEGER NOT NULL,
    `member_tag_id` INTEGER NOT NULL,
    `unit_type_id` INTEGER,
    `release_tag` TEXT, `_encryption_release_id` INTEGER NULL,
    PRIMARY KEY (`live_track_id`)
);

CREATE TABLE `live_setting_m` (
    `live_setting_id` INTEGER NOT NULL,
    `live_track_id` INTEGER NOT NULL,
    `difficulty` INTEGER NOT NULL,
    `stage_level` INTEGER NOT NULL,
    `attribute_icon_id` INTEGER NOT NULL,
    `live_icon_asset` TEXT NOT NULL,
    `live_icon_asset_en` TEXT,
    `asset_movie_id` INTEGER,
    `asset_background_id` INTEGER NOT NULL,
    `notes_setting_asset` TEXT NOT NULL,
    `notes_setting_asset_en` TEXT,
    `c_rank_score` INTEGER NOT NULL,
    `b_rank_score` INTEGER NOT NULL,
    `a_rank_score` INTEGER NOT NULL,
    `s_rank_score` INTEGER NOT NULL,
    `c_rank_combo` INTEGER NOT NULL,
    `b_rank_combo` INTEGER NOT NULL,
    `a_rank_combo` INTEGER NOT NULL,
    `s_rank_combo` INTEGER NOT NULL,
    `ac_flag` INTEGER NOT NULL,
    `swing_flag` INTEGER NOT NULL,
    `lane_count` INTEGER NOT NULL,
    `release_tag` TEXT, `_encryption_release_id` INTEGER NULL,
    PRIMARY KEY (`live_setting_id`)
);

CREATE TABLE `normal_live_m` (
    `live_difficulty_id` INTEGER NOT NULL,
    `live_setting_id` INTEGER NOT NULL,
    `capital_type` INTEGER NOT NULL,
    `capital_value` INTEGER NOT NULL,
    `default_unlocked_flag` INTEGER NOT NULL,
    `c_rank_complete` INTEGER NOT NULL,
    `b_rank_complete` INTEGER NOT NULL,
    `a_rank_complete` INTEGER NOT NULL,
    `s_rank_complete` INTEGER NOT NULL,
    PRIMARY KEY (`live_difficulty_id`)
);

CREATE TABLE `special_live_m` (
    `live_difficulty_id` INTEGER NOT NULL,
    `live_setting_id` INTEGER NOT NULL,
    `capital_type` INTEGER NOT NULL,
    `capital_value` INTEGER NOT NULL,
    `c_rank_complete` INTEGER NOT NULL,
    `b_rank_complete` INTEGER NOT NULL,
    `a_rank_complete` INTEGER NOT NULL,
    `s_rank_complete` INTEGER NOT NULL,
    `exclude_clear_count_flag` INTEGER NOT NULL,
    `exclude_effort_point_flag` INTEGER NOT NULL,
    `exclude_live_bonus_flag` INTEGER NOT NULL,
    PRIMARY KEY (`live_difficulty_id`)
);

CREATE TABLE `special_live_rotation_m` (
    `rotation_group_id` INTEGER NOT NULL,
    `live_difficulty_id` INTEGER NOT NULL,
    `base_date` TEXT NOT NULL,
    PRIMARY KEY (`rotation_group_id`,`base_date`)
);

CREATE TABLE `free_live_m` (
    `live_difficulty_id` INTEGER NOT NULL,
    `live_setting_id` INTEGER NOT NULL,
    `random_flag` INTEGER NOT NULL,
    PRIMARY KEY (`live_difficulty_id`)
);

CREATE TABLE `live_combo_m` (
    `combo_cnt` INTEGER NOT NULL,
    `score_rate` REAL NOT NULL,
    `add_love_cnt` INTEGER NOT NULL,
    PRIMARY KEY (`combo_cnt`)
);

CREATE TABLE `live_unit_reward_lot_m` (
    `live_unit_reward_lot_id` INTEGER NOT NULL,
    `difficulty` INTEGER NOT NULL,
    `condition_type` INTEGER NOT NULL,
    `rank` INTEGER,
    `live_unit_reward_group_id` INTEGER NOT NULL,
    `weight` INTEGER NOT NULL,
    PRIMARY KEY (`live_unit_reward_lot_id`)
);

CREATE TABLE `live_goal_reward_common_m` (
    `live_goal_reward_common_id` INTEGER NOT NULL,
    `live_type` INTEGER NOT NULL,
    `difficulty` INTEGER NOT NULL,
    `live_goal_type` INTEGER NOT NULL,
    `rank` INTEGER NOT NULL,
    `add_type` INTEGER NOT NULL,
    `item_id` INTEGER NOT NULL,
    `item_category_id` INTEGER,
    `amount` INTEGER NOT NULL,
    `item_option` TEXT,
    PRIMARY KEY (`live_goal_reward_common_id`)
);

CREATE TABLE `live_goal_reward_m` (
    `live_goal_reward_id` INTEGER NOT NULL,
    `live_difficulty_id` INTEGER NOT NULL,
    `live_goal_type` INTEGER NOT NULL,
    `rank` INTEGER NOT NULL,
    `add_type` INTEGER NOT NULL,
    `item_id` INTEGER NOT NULL,
    `item_category_id` INTEGER,
    `amount` INTEGER NOT NULL,
    `item_option` TEXT,
    PRIMARY KEY (`live_goal_reward_id`)
);

CREATE INDEX `idx_live_difficulty_id` ON `live_goal_reward_m`(`live_difficulty_id`);

CREATE TABLE `live_note_score_factor_m` (
    `effect_id` INTEGER NOT NULL,
    `difficulty` INTEGER NOT NULL,
    `score_factor` REAL NOT NULL,
    PRIMARY KEY (`effect_id`,`difficulty`)
);

CREATE TABLE `live_cutin_brightness_m` (
    `live_cutin_brightness_id` INTEGER NOT NULL,
    `brightness` INTEGER NOT NULL,
    PRIMARY KEY (`live_cutin_brightness_id`)
);

CREATE TABLE `training_mode_m` (
    `training_mode_id` INTEGER NOT NULL,
    `recovery_cost` INTEGER NOT NULL,
    `start_date` TEXT NOT NULL,
    PRIMARY KEY (`training_mode_id`)
);

CREATE TABLE `live_time_m` (
    `live_track_id` INTEGER NOT NULL,
    `live_time` REAL NOT NULL,
    PRIMARY KEY (`live_track_id`)
);

CREATE TABLE `live_skill_icon_m` (
    `skill_effect_type` INTEGER NOT NULL,
    `icon_asset` TEXT NOT NULL,
    `icon_asset_en` TEXT,
    `icon_order` INTEGER NOT NULL,
    `release_tag` TEXT, `_encryption_release_id` INTEGER NULL,
    PRIMARY KEY (`skill_effect_type`)
);
