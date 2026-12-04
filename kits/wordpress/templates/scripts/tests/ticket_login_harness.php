<?php
/**
 * Stand-ins for the WordPress functions the ticket login plugin calls, so its behaviour runs under the PHP CLI with
 * no WordPress (D07 T02 section 1). `test_ticket_login.py` drives it: one JSON case on stdin, one JSON report on
 * stdout when the script ends, however it ends (the plugin's `exit` after the redirect, `wp_die`, or the end).
 *
 * The case: `plugins` (the plugin files to load, in order), `query` (absent, or the value of `conclave_ticket`,
 * which may be an array), `option` (absent, or the stored ticket), `gone_before_delete` (another request removed
 * the ticket between this one's read and its delete), `replace_before_delete` (another request used the ticket and
 * the opener stored this newer one in that gap), `delete_fails` (the database refuses the DELETE), `users` (by ID: `login` and `caps`), `run_init` (whether to run the
 * `init` callbacks). The options table holds each value serialized, as WordPress's does, and `$wpdb` reads and deletes
 * against it. The report: every call in order, the options left and
 * the `init` callbacks registered.
 *
 * The opener's two programs (`STORE` and `DROP` in `open-dashboard.py`, D07 T02 section 2) run here as `wp eval`
 * runs them: the case names the file it is read from as the first argument, so standard input is left for the
 * digest the program reads, and `eval` holds the program (`read_fails`: the table read fails, as wpdb reports it). What it echoes is reported as `echo`, and the
 * `autoload` each option was last written with as `autoload`.
 *
 * @package Conclave
 */

define( 'ABSPATH', __DIR__ . '/' );
define( 'ARRAY_A', 'ARRAY_A' );

$GLOBALS['harness_case']    = json_decode( isset( $argv[1] ) ? file_get_contents( $argv[1] ) : stream_get_contents( STDIN ), true );
$GLOBALS['harness_echo']    = '';
$GLOBALS['harness_autoload'] = array();
$GLOBALS['harness_calls']   = array();
$GLOBALS['harness_actions'] = array();
$GLOBALS['harness_options'] = isset( $GLOBALS['harness_case']['options'] ) && is_array( $GLOBALS['harness_case']['options'] )
	? $GLOBALS['harness_case']['options']
	: array();
$GLOBALS['harness_sessions'] = isset( $GLOBALS['harness_case']['sessions'] ) && is_array( $GLOBALS['harness_case']['sessions'] )
	? $GLOBALS['harness_case']['sessions']
	: array();
$GLOBALS['harness_custom_session_store'] = ! empty( $GLOBALS['harness_case']['custom_session_store'] );
$GLOBALS['harness_subclass_session_store'] = ! empty( $GLOBALS['harness_case']['subclass_session_store'] );
if ( array_key_exists( 'option', $GLOBALS['harness_case'] ) ) {
	$GLOBALS['harness_options']['conclave_login_ticket'] = $GLOBALS['harness_case']['option'];
}
if ( array_key_exists( 'query', $GLOBALS['harness_case'] ) ) {
	$_GET['conclave_ticket'] = $GLOBALS['harness_case']['query'];
}
if ( array_key_exists( 'method', $GLOBALS['harness_case'] ) ) {
	if ( null === $GLOBALS['harness_case']['method'] ) {
		unset( $_SERVER['REQUEST_METHOD'] );
	} else {
		$_SERVER['REQUEST_METHOD'] = $GLOBALS['harness_case']['method'];
	}
} else {
	$_SERVER['REQUEST_METHOD'] = 'GET';
}

function harness_record( $name, $args ) {
	$GLOBALS['harness_calls'][] = array( $name, $args );
}

register_shutdown_function(
	function () {
		$init = array();
		foreach ( $GLOBALS['harness_actions'] as $action ) {
			if ( 'init' === $action[0] ) {
				$init[] = array( $action[1], $action[2] );
			}
		}
		echo json_encode(
			array(
				'calls'    => $GLOBALS['harness_calls'],
				'options'  => (object) $GLOBALS['harness_options'],
				'init'     => $init,
				'echo'     => $GLOBALS['harness_echo'],
				'autoload' => (object) $GLOBALS['harness_autoload'],
				'sessions' => (object) $GLOBALS['harness_sessions'],
			)
		);
	}
);

function add_action( $hook, $callback, $priority = 10, $accepted_args = 1 ) {
	harness_record( 'add_action', array( $hook, $callback, $priority ) );
	$GLOBALS['harness_actions'][] = array( $hook, $callback, $priority );
}

function do_action( $hook, ...$args ) {
	$described = array_map(
		function ( $arg ) {
			return is_object( $arg ) ? array( 'object' => $arg->ID ) : $arg;
		},
		$args
	);
	harness_record( 'do_action', array_merge( array( $hook ), $described ) );
}

/**
 * The two `$wpdb` calls the plugin makes, against the options table above.
 */
class Harness_Wpdb {
	public $options    = 'wp_options';
	public $usermeta   = 'wp_usermeta';
	public $last_error = '';

	public function prepare( $sql, ...$args ) {
		return array( $sql, $args );
	}

	public function get_var( $query ) {
		$name = $query[1][0];
		harness_record( 'wpdb_get_var', array( $name ) );
		if ( ! empty( $GLOBALS['harness_case']['read_fails'] ) ) {
			$this->last_error = 'MySQL server has gone away';   // as wpdb reports a failed query: null and an error
			return null;
		}
		if ( 0 === strpos( (string) $name, 'conclave_login_ticket_spent_' ) && ! empty( $GLOBALS['harness_case']['spent_read_fails'] ) ) {
			$this->last_error = 'MySQL server has gone away';
			return null;
		}
		if ( 'conclave_login_ticket' === $name && ! empty( $GLOBALS['harness_case']['interleave_after_first_spent_read'] ) ) {
			$injected = $GLOBALS['harness_case']['interleave_after_first_spent_read'];
			$GLOBALS['harness_case']['interleave_after_first_spent_read'] = null;
			foreach ( $injected as $opt_name => $opt_val ) {
				$GLOBALS['harness_options'][ $opt_name ] = $opt_val;
			}
		}
		return array_key_exists( $name, $GLOBALS['harness_options'] ) ? serialize( $GLOBALS['harness_options'][ $name ] ) : null;
	}

	public function get_row( $query, $output = null ) {
		$uid = (string) $query[1][0];
		harness_record( 'wpdb_get_row', array( $uid ) );
		if ( ! empty( $GLOBALS['harness_case']['read_fails'] ) ) {
			$this->last_error = 'MySQL server has gone away';
			return null;
		}
		if ( ! array_key_exists( $uid, $GLOBALS['harness_sessions'] ) ) {
			return null;
		}
		return array(
			'umeta_id'   => (int) $uid,
			'meta_value' => serialize( $GLOBALS['harness_sessions'][ $uid ] ),
		);
	}

	public function query( $query ) {
		$sql = $query[0];
		if ( "UPDATE wp_usermeta SET meta_value = %s WHERE umeta_id = %d AND meta_value = %s" === $sql ) {
			$new_val  = $query[1][0];
			$uid      = (string) $query[1][1];
			$expected = $query[1][2];
			harness_record( 'wpdb_update_usermeta', array( $uid ) );
			if ( ! empty( $GLOBALS['harness_case']['concurrent_login_before_session_update'] ) ) {
				$concurrent = $GLOBALS['harness_case']['concurrent_login_before_session_update'];
				$GLOBALS['harness_case']['concurrent_login_before_session_update'] = null;
				if ( ! isset( $GLOBALS['harness_sessions'][ $uid ] ) || ! is_array( $GLOBALS['harness_sessions'][ $uid ] ) ) {
					$GLOBALS['harness_sessions'][ $uid ] = array();
				}
				foreach ( $concurrent as $k => $v ) {
					$GLOBALS['harness_sessions'][ $uid ][ $k ] = $v;
				}
			}
			if ( ! array_key_exists( $uid, $GLOBALS['harness_sessions'] ) ) {
				return 0;
			}
			if ( serialize( $GLOBALS['harness_sessions'][ $uid ] ) !== $expected ) {
				return 0;
			}
			$GLOBALS['harness_sessions'][ $uid ] = unserialize( $new_val );
			return 1;
		}
		if ( 'DELETE FROM wp_options WHERE option_name LIKE %s' === $sql ) {
			$prefix  = rtrim( (string) $query[1][0], '%' );
			$deleted = 0;
			foreach ( array_keys( $GLOBALS['harness_options'] ) as $opt_key ) {
				if ( 0 === strpos( (string) $opt_key, $prefix ) ) {
					unset( $GLOBALS['harness_options'][ $opt_key ] );
					$deleted++;
				}
			}
			return $deleted;
		}
		$name  = $query[1][0];
		$value = isset( $query[1][1] ) ? $query[1][1] : null;
		$case  = $GLOBALS['harness_case'];
		if ( ! empty( $case['gone_before_delete'] ) ) {
			unset( $GLOBALS['harness_options'][ $name ] );
		}
		if ( array_key_exists( 'replace_before_delete', $case ) ) {
			$GLOBALS['harness_options'][ $name ] = $case['replace_before_delete'];
		}
		harness_record( 'wpdb_delete', array( $name ) );
		if ( ! empty( $case['delete_fails'] ) ) {
			return false;   // the database refused the DELETE: the ticket stays where it is
		}
		if ( 'DELETE FROM wp_options WHERE option_name = %s' === $query[0] ) {
			// By name only, as delete_option does: whatever ticket is there now goes.
			$had = array_key_exists( $name, $GLOBALS['harness_options'] );
			unset( $GLOBALS['harness_options'][ $name ] );
			return $had ? 1 : 0;
		}
		if ( 'DELETE FROM wp_options WHERE option_name = %s AND option_value = %s' !== $query[0] ) {
			return false;
		}
		if ( array_key_exists( $name, $GLOBALS['harness_options'] ) && serialize( $GLOBALS['harness_options'][ $name ] ) === $value ) {
			unset( $GLOBALS['harness_options'][ $name ] );
			return 1;
		}
		return 0;
	}
}
$GLOBALS['wpdb'] = new Harness_Wpdb();

function maybe_unserialize( $value ) {
	if ( ! is_string( $value ) ) {
		return $value;
	}
	$out = @unserialize( $value );
	return ( false === $out && 'b:0;' !== $value ) ? $value : $out;
}

function wp_cache_delete( $key, $group = '' ) {
	harness_record( 'wp_cache_delete', array( $key, $group ) );
	return true;
}

function get_option( $name, $default = false ) {
	harness_record( 'get_option', array( $name ) );
	return array_key_exists( $name, $GLOBALS['harness_options'] ) ? $GLOBALS['harness_options'][ $name ] : $default;
}

function add_option( $name, $value = '', $deprecated = '', $autoload = 'yes' ) {
	harness_record( 'add_option', array( $name, $autoload ) );
	if ( ! empty( $GLOBALS['harness_case']['add_option_fails'] ) || ! empty( $GLOBALS['harness_case']['update_option_fails'] ) ) {
		return false;
	}
	if ( array_key_exists( $name, $GLOBALS['harness_options'] ) ) {
		return false;
	}
	$GLOBALS['harness_options'][ $name ]  = $value;
	$GLOBALS['harness_autoload'][ $name ] = $autoload;
	return true;
}

function update_option( $name, $value, $autoload = null ) {
	harness_record( 'update_option', array( $name, $autoload ) );
	if ( ! empty( $GLOBALS['harness_case']['update_option_fails'] ) ) {
		return false;
	}
	if ( ! empty( $GLOBALS['harness_case']['read_back_differs'] ) ) {
		$value = 'not the ticket';   // the write landed as something else: the read-back must catch it
	}
	$GLOBALS['harness_options'][ $name ]  = $value;
	$GLOBALS['harness_autoload'][ $name ] = $autoload;
	return true;
}

function delete_option( $name ) {
	harness_record( 'delete_option', array( $name ) );
	$had = array_key_exists( $name, $GLOBALS['harness_options'] );
	unset( $GLOBALS['harness_options'][ $name ] );
	return $had;
}

function get_userdata( $id ) {
	harness_record( 'get_userdata', array( $id ) );
	$users = isset( $GLOBALS['harness_case']['users'] ) ? $GLOBALS['harness_case']['users'] : array();
	if ( ! isset( $users[ (string) $id ] ) ) {
		return false;
	}
	$user             = new stdClass();
	$user->ID         = $id;
	$user->user_login = $users[ (string) $id ]['login'];
	$user->caps       = $users[ (string) $id ]['caps'];
	return $user;
}

function user_can( $user, $capability ) {
	harness_record( 'user_can', array( $user->ID, $capability ) );
	return in_array( $capability, $user->caps, true );
}

function wp_unslash( $value ) {
	return $value;
}

function esc_html__( $text, $domain = 'default' ) {
	return $text;
}

function nocache_headers() {
	harness_record( 'nocache_headers', array() );
}

function wp_set_current_user( $id ) {
	harness_record( 'wp_set_current_user', array( $id ) );
}

function wp_set_auth_cookie( $id, $remember = false ) {
	harness_record( 'wp_set_auth_cookie', array( $id, $remember ) );
}

function admin_url() {
	return 'https://example.com/wp-admin/';
}

function wp_safe_redirect( $location ) {
	harness_record( 'wp_safe_redirect', array( $location ) );
	return true;
}

function wp_die( $message = '', $title = '', $args = array() ) {
	harness_record( 'wp_die', array( $message, isset( $args['response'] ) ? $args['response'] : null ) );
	exit;
}

class WP_Session_Tokens {
	protected $user_id;

	public function __construct( $user_id ) {
		$this->user_id = (int) $user_id;
	}

	public static function get_instance( $user_id ) {
		if ( ! empty( $GLOBALS['harness_custom_session_store'] ) ) {
			return new Harness_Custom_Session_Tokens( $user_id );
		}
		if ( ! empty( $GLOBALS['harness_subclass_session_store'] ) ) {
			return new Harness_Subclass_Session_Tokens( $user_id );
		}
		return new WP_User_Meta_Session_Tokens( $user_id );
	}
}

class Harness_Custom_Session_Tokens extends WP_Session_Tokens {}

class WP_User_Meta_Session_Tokens extends WP_Session_Tokens {
	protected function get_sessions() {
		$key = (string) $this->user_id;
		return isset( $GLOBALS['harness_sessions'][ $key ] ) && is_array( $GLOBALS['harness_sessions'][ $key ] )
			? $GLOBALS['harness_sessions'][ $key ]
			: array();
	}

	protected function update_session( $verifier, $session = null ) {
		$key = (string) $this->user_id;
		if ( ! isset( $GLOBALS['harness_sessions'][ $key ] ) || ! is_array( $GLOBALS['harness_sessions'][ $key ] ) ) {
			$GLOBALS['harness_sessions'][ $key ] = array();
		}
		if ( null === $session ) {
			unset( $GLOBALS['harness_sessions'][ $key ][ $verifier ] );
		} else {
			$GLOBALS['harness_sessions'][ $key ][ $verifier ] = $session;
		}
	}
}

class Harness_Subclass_Session_Tokens extends WP_User_Meta_Session_Tokens {}

foreach ( $GLOBALS['harness_case']['plugins'] as $plugin ) {
	require $plugin;
}
if ( ! empty( $GLOBALS['harness_case']['run_init'] ) ) {
	foreach ( $GLOBALS['harness_actions'] as $action ) {
		if ( 'init' === $action[0] ) {
			call_user_func( $action[1] );
		}
	}
}
if ( isset( $GLOBALS['harness_case']['eval'] ) ) {
	ob_start();
	( function () {
		eval( $GLOBALS['harness_case']['eval'] );   // a function scope, as WP-CLI's eval gives it
	} )();
	$GLOBALS['harness_echo'] = ob_get_clean();
}
