#!/usr/local/bin/perl
use strict;
use warnings;
require './bsdfdisk-lib.pl';
our (%in, %text);
ReadParse();
my $remove = $in{remove} // '';
my $selected = $in{file} // '';
if (length $remove) {
    require_disk_access('partitions');
    error($text{backup_changed}) unless ($ENV{REQUEST_METHOD} // '') eq 'POST'
        && !$in{save} && !$in{download} && $remove =~ /\A(?:review|apply)\z/;
    if ($remove eq 'apply') {
        ($in{ack} // '') eq '1' or error($text{backup_changed});
        begin_disk_write();
        my $err = delete_table_backup($selected,$in{snapshot} // '');
        end_disk_write();
        error($err) if $err;
        webmin_log('backup_delete','object',$selected);
        delete @in{qw(file other)};
    }
}
if ($in{'save'}) {
    begin_disk_write();
    my ($disk) = grep { $_->{'device'} eq ($in{'device'} // '') } list_disks_partitions();
    error($text{'disk_egone'}) unless $disk && $disk->{'scheme'};
    my $err = backup_partition_tables($disk);
    end_disk_write();
    error($err) if $err;
}
my @files = table_backup_names();
my %known = map { $_ => 1 } @files;
my $read = sub {
    my ($name) = @_;
    error($text{'backup_error'}) unless $known{$name};
    open my $fh, '<', table_backup_dir() . "/$name" or error($text{'backup_error'});
    binmode $fh;
    local $/;
    my $data = <$fh>;
    close $fh;
    return $data;
};
if ($in{'download'}) {
    my $data = $read->($in{'download'});
    (my $filename = $in{download}) =~ tr{/}{-};
    print "Content-Type: application/octet-stream\r\n",
          "Content-Disposition: attachment; filename=\"$filename\"\r\n",
          "Cache-Control: no-store\r\n\r\n", $data;
    exit;
}
ui_print_header(undef, $text{'backup_title'}, '');
if ($remove eq 'review') {
    my $set = table_backup_set($selected) or error($text{backup_changed});
    print ui_alert_box(html_escape($text{backup_delete_warn}),'warning'),'<ul>';
    print '<li>',html_escape($_),'</li>' for grep { !/\.geometry$/ } sort keys %$set;
    print '</ul>',ui_form_start('backups.cgi','post'),ui_hidden('file',$selected),
        ui_hidden('snapshot',table_backup_digest($set)),ui_hidden('remove','apply'),
        '<p>',ui_checkbox('ack',1,$text{backup_delete_ack},0),'</p>',
        danger_controls(ui_form_end([[undef,$text{backup_delete}]]));
    ui_print_footer('backups.cgi',$text{backup_title});
    exit;
}
print ui_alert_box($text{backup_deleted},'info') if $remove eq 'apply';
print ui_alert_box($text{'backup_saved'}, 'info') if $in{'save'};
print ui_alert_box($text{'backup_info'}, 'info');
if (@files) {
    my @opts = map { [$_, $_] } @files;
    print ui_form_start('backups.cgi','get');
    print ui_table_start($text{'backup_compare'}, undef, 2);
    print ui_table_row($text{'backup_file'}, ui_select('file', $in{'file'} || $files[0], \@opts));
    print ui_table_row($text{'backup_other'}, ui_select('other', $in{'other'} // '', [['','-'], @opts]));
    print ui_table_end(), ui_form_end([[undef,$text{'backup_compare'}]]);
    print "<div style='display:flex;gap:1em;flex-wrap:wrap'>";
    for my $name ($in{'file'} || $files[0], $in{'other'}) {
        next unless $name;
        my $data = $read->($name);
        print "<div style='flex:1 1 24em;min-width:0'><b>$name</b> ",
              "<a download href='backups.cgi?download=$name'>$text{'backup_download'}</a>",
              "<pre style='overflow:auto'>",html_escape($data),"</pre></div>";
    }
    print "</div>";
    if (disk_access('partitions')) {
        my $file = $in{file} || $files[0];
        if (is_using_gpart() && disk_access('destroy_table') &&
            $file =~ m{\A[^/]+/([a-z]+[0-9]+)\.gpart\z}) {
            my $device = "/dev/$1";
            print danger_controls(disk_action('disk_table.cgi',$text{backup_restore},
                html_escape(text('restore_hint',$file,$device)),
                [['device',$device],['file',$file],['operation','restore']]));
        }
        print danger_controls(disk_action('backups.cgi',$text{backup_delete},
            html_escape(text('backup_delete_hint',$file)),[['file',$file],['remove','review']]));
    }
}
else {
    print $text{'backup_none'};
}
ui_print_footer('', $text{'index_title'});
