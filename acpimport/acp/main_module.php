<?php
/**
 * phpBB Gallery - ACP Import Extension
 *
 * @package   phpbbgallery/acpimport
 * @author    nickvergessen
 * @author    satanasov
 * @author    Leinad4Mind
 * @copyright 2007-2012 nickvergessen, 2014- satanasov, 2018- Leinad4Mind
 * @license   GPL-2.0-only
 */

namespace phpbbgallery\acpimport\acp;

class main_module
{
	public $u_action;
	public $tpl_name;
	public $page_title;

	function main($id, $mode)
	{
		global $user, $phpbb_container, $gallery_url, $gallery_config, $gallery_album;

		$gallery_url = $phpbb_container->get('phpbbgallery.core.url');
		$gallery_config = $phpbb_container->get('phpbbgallery.core.config');
		$gallery_album = $phpbb_container->get('phpbbgallery.core.album');
		$gallery_url->_include('functions_display', 'phpbb');

		$user->add_lang_ext('phpbbgallery/core', array('gallery_acp', 'gallery'));
		$this->tpl_name = 'gallery_acpimport';
		add_form_key('acp_gallery');

		$this->page_title = $user->lang['ACP_IMPORT_ALBUMS'];
		$this->import();
	}

	function import()
	{
		global $db, $template, $user, $phpbb_container, $gallery_url, $request, $table_prefix, $gallery_album;

		$import_schema = $request->variable('import_schema', '');
		if ($import_schema !== '')
		{
			$this->process_import($import_schema);
			return;
		}

		$images = $request->variable('images', array(''), true);
		if ($request->is_set_post('submit') || $images)
		{
			if (!check_form_key('acp_gallery'))
			{
				trigger_error('FORM_INVALID', E_USER_WARNING);
			}
			if (!$images)
			{
				trigger_error('NO_FILE_SELECTED', E_USER_WARNING);
			}

			// Only a blank name means the current administrator.
			$username = $request->variable('username', '', true);
			$sql = 'SELECT username, user_colour, user_id
				FROM ' . USERS_TABLE . '
				WHERE ' . ($username === '' ? 'user_id = ' . (int) $user->data['user_id'] :
					"username_clean = '" . $db->sql_escape(utf8_clean_string($username)) . "'");
			$result = $db->sql_query($sql);
			$user_row = $db->sql_fetchrow($result);
			$db->sql_freeresult($result);
			if (!$user_row)
			{
				trigger_error($user->lang('NO_USER') . adm_back_link($this->u_action), E_USER_WARNING);
			}
			if (!is_writable($gallery_url->path('import')))
			{
				trigger_error($user->lang('IMPORT_SCHEMA_FAILED') . adm_back_link($this->u_action), E_USER_WARNING);
			}

			$album_id = $request->variable('album_id', 0);
			if ($request->is_set_post('users_pega'))
			{
				$image_user = clone $phpbb_container->get('phpbbgallery.core.user');
				$image_user->set_user_id($user_row['user_id']);
				$album_id = $image_user->get_data('personal_album_id');
				if (!$album_id)
				{
					$album_id = $gallery_album->generate_personal_album($user_row['username'], $user_row['user_id'], $user_row['user_colour'], $image_user);
				}
			}

			// Where do we put them to?
			$sql = 'SELECT album_id, album_name
				FROM ' . $table_prefix . 'gallery_albums
				WHERE album_id = ' . (int) $album_id;
			$result = $db->sql_query($sql);
			$album_row = $db->sql_fetchrow($result);
			$db->sql_freeresult($result);
			if (!$album_row)
			{
				trigger_error('HACKING_ATTEMPT', E_USER_WARNING);
			}

			$import_schema = $this->create_import_schema(array(
				'album_id'		=> (int) $album_row['album_id'],
				'user_id'		=> (int) $user_row['user_id'],
				'start_time'	=> time(),
				'num_offset'	=> $request->variable('image_num', 0),
				'done_images'	=> 0,
				'image_name'	=> $request->variable('image_name', '', true),
				'filename'		=> $request->variable('filename', '') === 'filename',
				'images'		=> array_values(array_unique($images)),
				'errors'		=> array(),
			));
			if (!$import_schema)
			{
				trigger_error($user->lang('IMPORT_SCHEMA_FAILED') . adm_back_link($this->u_action), E_USER_WARNING);
			}

			meta_refresh(2, $this->u_action . "&amp;import_schema=$import_schema");
			trigger_error('IMPORT_SCHEMA_CREATED');
		}

		foreach ($this->import_files() as $key => $file)
		{
			$template->assign_block_vars('imagerow', array(
				'FILE_KEY'	=> $key,
				'FILE_NAME'	=> $file['label'],
			));
		}

		$template->assign_vars(array(
			'S_IMPORT_IMAGES'				=> true,
			'ACP_GALLERY_TITLE'				=> $user->lang['ACP_IMPORT_ALBUMS'],
			'ACP_GALLERY_TITLE_EXPLAIN'		=> $user->lang['ACP_IMPORT_ALBUMS_EXPLAIN'],
			'L_IMPORT_DIR_EMPTY'			=> sprintf($user->lang['IMPORT_DIR_EMPTY'], $gallery_url->path('import')),
			'S_ALBUM_IMPORT_ACTION'			=> $this->u_action,
			'S_SELECT_IMPORT' 				=> $gallery_album->get_albumbox(false, 'album_id', false, false, false, (int) \phpbbgallery\core\block::PUBLIC_ALBUM, (int) \phpbbgallery\core\block::TYPE_UPLOAD),
			'U_FIND_USERNAME'				=> $gallery_url->append_sid('phpbb', 'memberlist', 'mode=searchuser&amp;form=acp_gallery&amp;field=username&amp;select_single=true'),
		));
	}

	/**
	 * Resolve selections against the actual directory entries. Preserve the bytes of
	 * legacy and decomposed filenames even when phpBB normalises submitted UTF-8.
	 */
	private function import_files()
	{
		global $gallery_url, $gallery_config;

		$directory = $gallery_url->path('import');
		$files = array();
		foreach (new \FilesystemIterator($directory) as $entry)
		{
			$extension = strtolower(rtrim($entry->getExtension()));
			$extension = ($extension === 'jpeg') ? 'jpg' : $extension;
			if (!in_array($extension, array('jpg', 'png', 'gif', 'webp'), true) || !$gallery_config->get('allow_' . $extension) ||
				$entry->isLink() || !$entry->isFile())
			{
				continue;
			}

			$option = \phpbbgallery\core\file\file::filename_option($entry->getFilename());
			$files[$option['key']] = $option + array('path' => $entry->getPathname(), 'extension' => $extension);
		}
		uksort($files, 'strnatcasecmp');
		return $files;
	}

	/**
	 * Each redirect gets an exclusive, single-use progress file. A short write
	 * must not replace the previous checkpoint or produce a success redirect.
	 */
	private function create_import_schema($batch)
	{
		global $gallery_url;

		$token = bin2hex(random_bytes(16));
		$path = $gallery_url->path('import') . $token . '.json';
		$data = json_encode($batch);
		if ($data === false || !($fp = @fopen($path, 'xb')))
		{
			return false;
		}

		$written = @fwrite($fp, $data) === strlen($data) && @fflush($fp);
		if (!@fclose($fp) || !$written)
		{
			@unlink($path);
			return false;
		}
		return $token;
	}

	private function process_import($token)
	{
		global $db, $gallery_url, $table_prefix, $user;

		$directory = $gallery_url->path('import');
		$path = $directory . $token . '.json';
		if (!preg_match('/^[a-f0-9]{32}$/D', $token) || is_link($path) || !($fp = @fopen($path, 'r+b')) ||
			!flock($fp, LOCK_EX | LOCK_NB) || !is_file($path))
		{
			trigger_error($user->lang('MISSING_IMPORT_SCHEMA', $token . '.json') . adm_back_link($this->u_action), E_USER_WARNING);
		}

		$batch = json_decode(stream_get_contents($fp), true);
		if (!is_writable($directory) || !isset($batch['album_id'], $batch['user_id'], $batch['start_time'], $batch['num_offset'],
			$batch['done_images'], $batch['image_name'], $batch['filename'], $batch['images'], $batch['errors']) ||
			!is_array($batch['images']) || !is_array($batch['errors']))
		{
			trigger_error($user->lang('IMPORT_SCHEMA_FAILED') . adm_back_link($this->u_action), E_USER_WARNING);
		}

		// The album or the intended author may have disappeared between requests.
		$sql = 'SELECT u.username, u.user_colour, u.user_id
			FROM ' . USERS_TABLE . ' u, ' . $table_prefix . 'gallery_albums a
			WHERE a.album_id = ' . (int) $batch['album_id'] . '
				AND u.user_id = ' . (int) $batch['user_id'];
		$result = $db->sql_query($sql);
		$author = $db->sql_fetchrow($result);
		$db->sql_freeresult($result);
		if (!$author)
		{
			trigger_error($user->lang('IMPORT_SCHEMA_FAILED') . adm_back_link($this->u_action), E_USER_WARNING);
		}

		$files = $this->import_files();
		$prepared = array();
		$next = null;
		$saved = false;
		try
		{
			foreach (array_splice($batch['images'], 0, 10) as $key)
			{
				if (!isset($files[$key]))
				{
					$batch['errors'][] = $user->lang('FILE_NOT_FOUND', $key);
					continue;
				}

				$file = $files[$key];
				$data = $this->prepare_image($file, $batch, $author);
				if (!is_array($data))
				{
					$batch['errors'][] = $data;
					continue;
				}
				$prepared[$file['path']] = $data;
				$batch['done_images']++;
			}

			// Persist the next checkpoint before committing this group or removing any originals.
			$next = $batch['images'] ? $this->create_import_schema($batch) : null;
			$saved = $next !== false && $this->save_images($prepared, $batch);
		}
		finally
		{
			if ($saved)
			{
				// Invalidate the committed batch while locked, even for requests that already opened it.
				@ftruncate($fp, 0);
			}
			fclose($fp);
			if ($saved)
			{
				// Windows may refuse to remove an open file.
				@unlink($path);
			}
			else
			{
				foreach ($prepared as $data)
				{
					@unlink($gallery_url->path('upload') . $data['image_filename']);
				}
				if ($next)
				{
					@unlink($directory . $next . '.json');
				}
			}
		}
		if (!$saved)
		{
			trigger_error($user->lang('IMPORT_SCHEMA_FAILED') . adm_back_link($this->u_action), E_USER_WARNING);
		}

		foreach ($prepared as $source => $data)
		{
			@unlink($source);
		}

		if ($next)
		{
			meta_refresh(1, $this->u_action . "&amp;import_schema=$next");
			trigger_error($user->lang('IMPORT_DEBUG_MES', $batch['done_images'], count($batch['images'])));
		}
		if ($batch['errors'])
		{
			trigger_error($user->lang('IMPORT_FINISHED_ERRORS', $batch['done_images']) . implode('<br />', $batch['errors']) . adm_back_link($this->u_action), E_USER_WARNING);
		}
		trigger_error($user->lang('IMPORT_FINISHED', $batch['done_images']) . adm_back_link($this->u_action));
	}

	/** Insert the prepared rows and account for them exactly once. */
	private function save_images($prepared, $batch)
	{
		global $db, $table_prefix, $phpbb_container, $gallery_config, $gallery_album;

		$db->sql_return_on_error(true);
		$success = false;
		try
		{
			if (!$db->sql_transaction('begin'))
			{
				return false;
			}
			foreach ($prepared as $data)
			{
				$sql = 'INSERT INTO ' . $table_prefix . 'gallery_images ' . $db->sql_build_array('INSERT', $data);
				if (!$db->sql_query($sql) || $db->sql_affectedrows() != 1)
				{
					return false;
				}
			}
			if ($prepared)
			{
				$image_user = clone $phpbb_container->get('phpbbgallery.core.user');
				$image_user->set_user_id($batch['user_id']);
				if (!$image_user->update_images(count($prepared)) || !$db->get_transaction())
				{
					return false;
				}
				$gallery_config->inc('num_images', count($prepared));
				$gallery_album->update_info($batch['album_id']);
			}
			// SQLite can also emit a PHP warning on a failed deferred constraint.
			$success = $db->get_transaction() && @$db->sql_transaction('commit');
			return $success;
		}
		finally
		{
			if (!$success && $db->get_transaction())
			{
				$db->sql_transaction('rollback');
			}
			$db->sql_return_on_error(false);
		}
	}

	/**
	 * Prepare a copy for insertion. Return the row or a localised per-file error.
	 * The source stays untouched until the batch and its counts have committed.
	 */
	private function prepare_image($file, $batch, $author)
	{
		global $user, $gallery_url, $gallery_config, $phpbb_container, $phpbb_dispatcher;

		$source = $file['path'];
		$name = $file['name'];
		$info = @getimagesize($source);
		if (!$info || empty($info['mime']))
		{
			return $name . ' &ndash; ' . $user->lang('NOT_ALLOWED_FILE_TYPE');
		}
		if ($info['mime'] !== \phpbbgallery\core\file\file::mimetype_by_filename($name))
		{
			return $user->lang('FILETYPE_MIMETYPE_MISMATCH', $name, $info['mime']);
		}

		$image_filename = bin2hex(random_bytes(16)) . '.' . $file['extension'];
		$file_link = $gallery_url->path('upload') . $image_filename;
		$error = $user->lang('IMPORT_FILE_FAILED', $name);
		$keep = false;
		try
		{
			$size = @filesize($source);
			if (!$size || !@copy($source, $file_link) || $size !== @filesize($file_link))
			{
				return $error;
			}

			$image_tools = $phpbb_container->get('phpbbgallery.core.file.tool');
			$max_width = $gallery_config->get('max_width');
			$max_height = $gallery_config->get('max_height');
			$image_tools->set_image_options($gallery_config->get('max_filesize'), $max_height, $max_width);
			// This service, including its decoded pixels and resize flag, is shared.
			$image_tools->set_image_data($file_link, '', $size, true);

			$additional_sql_data = array();
			/**
			* Event to trigger before mass update
			*
			* @event phpbbgallery.acpimport.update_image_before
			* @var	array	additional_sql_data		array of additional sql_data
			* @var	string	file_link				String with real file link
			* @since 1.2.0
			*/
			$vars = array('additional_sql_data', 'file_link');
			extract($phpbb_dispatcher->trigger_event('phpbbgallery.acpimport.update_image_before', compact($vars)));

			if ($gallery_config->get('allow_resize') && ($info[0] > $max_width || $info[1] > $max_height) &&
				!$this->resize_image($image_tools, $file_link))
			{
				return $error;
			}
			$file_updated = (bool) $image_tools->resized;

			/**
			* Event to trigger before mass update
			*
			* @event phpbbgallery.acpimport.update_image
			* @var	array	additional_sql_data		array of additional sql_data
			* @var	bool	file_updated			is file resized
			* @since 1.2.0
			*/
			$vars = array('additional_sql_data', 'file_updated');
			extract($phpbb_dispatcher->trigger_event('phpbbgallery.acpimport.update_image', compact($vars)));

			if ($batch['filename'] || $batch['image_name'] === '')
			{
				$title = str_replace('_', ' ', substr($name, 0, strrpos($name, '.')));
			}
			else
			{
				$title = str_replace('{NUM}', $batch['num_offset'] + $batch['done_images'], $batch['image_name']);
			}

			$row = array(
				'image_filename'		=> $image_filename,
				'image_name'			=> $title,
				'image_name_clean'		=> utf8_clean_string($title),
				'image_desc'			=> '',
				'image_desc_uid'		=> '',
				'image_desc_bitfield'	=> '',
				'image_user_id'			=> $author['user_id'],
				'image_username'		=> $author['username'],
				'image_username_clean'	=> utf8_clean_string($author['username']),
				'image_user_colour'		=> $author['user_colour'],
				'image_user_ip'			=> $user->ip,
				'image_time'			=> $batch['start_time'] + $batch['done_images'],
				'image_album_id'		=> $batch['album_id'],
				'image_status'			=> (int) \phpbbgallery\core\block::STATUS_APPROVED,
				'filesize_upload'		=> filesize($file_link),
			);
			$row = array_merge($row, $additional_sql_data);
			$keep = true;
			return $row;
		}
		finally
		{
			if (!$keep)
			{
				@unlink($file_link);
			}
		}
	}

	/** GD can return false or throw on damaged data, even with a readable header. */
	private function resize_image($tools, $path)
	{
		try
		{
			@$tools->read_image();
			if (!$tools->image)
			{
				return false;
			}
			@$tools->resize_image($tools->max_width, $tools->max_height);
			if (!$tools->resized || !$tools->image || @$tools->write_image($path, -1, true) === false)
			{
				return false;
			}
		}
		catch (\Error $e)
		{
			return false;
		}

		clearstatcache(true, $path);
		$saved = @getimagesize($path);
		return $saved && $saved[0] == $tools->image_size['width'] && $saved[1] == $tools->image_size['height'];
	}
}
