#! /usr/local/bin/perl -w
#
# Copyright (C) 2002 Christophe Kalt
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions
# are met:
# 1. Redistributions of source code must retain the above copyright
#    notice, this list of conditions and the following disclaimer.
# 2. Redistributions in binary form must reproduce the above copyright
#    notice, this list of conditions and the following disclaimer in the
#    documentation and/or other materials provided with the distribution.
# 3. All advertising materials mentioning features or use of this software
#    must display the following acknowledgement:
#      This product includes software developed by Christophe Kalt.
# 4. The name of the author may not be used to endorse or promote products
#     derived from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE AUTHOR ``AS IS'' AND ANY EXPRESS OR
# IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES
# OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED.
# IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
# SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
# TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
# PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
# LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
# NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE,
# EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#
# $Id: drraw.cgi,v 1.12 2002-12-19 00:41:52 kalt Exp $
#
# Home Page -- http://web.taranis.org/drraw/
#

use strict;
use Fcntl;
use File::Find;
use CGI qw(:standard :html3 *table -no_xhtml);
use CGI::Carp qw(fatalsToBrowser);

###############################################################################
### CONFIGURATION SECTION
###############################################################################

# The following line is needed if "RRDs.pm" was not installed in a
# directory mentioned in your perl's @INC.
#use lib '/usr/local/rrdtool/lib/perl';

# Directories where Round Robin Databases may be found
# They will be searched recursively for files matching *.rrd
my %rrddirs = ('/here/are/some/files'	=> '[Label1] ',
               '/here/are/other/files'	=> '[Label2] ',
               );

# Names of defined RRAs and the names to use on the graphs
my @rranames = ( 'MIN', 'AVERAGE', 'MAX', 'LAST' );
my %rranames = ( 'MIN'		=> 'Min',
                 'AVERAGE'	=> 'Avg',
                 'MAX'		=> 'Max',
                 'LAST',	=> 'Last'
                 );

# Viewer automatic refresh timer
my $vrefresh = '300';

# Default Views and their names
my @dv_def  = ( 'end - 28 hours', 'end - 1 week', 'end - 1 month', 'end - 1 year' );
my @dv_name = ( 'Past 28 Hours', 'Past Week', 'Past Month', 'Past Year' );

# Graph Overlay
my $overlay = '/somewhere/logo.gd';

# Where to save data and store temporary files
# These directories MUST EXIST and the user running CGI scripts must have
# read AND write access to them.  It is entirely safe to delete any content
# found in the temporary directory.
my $saved_dir = '/somwhere/drraw/saved';
my $tmp_dir = '/somewhere/drraw/tmp';

###############################################################################
### END OF CONFIGURATION SECTION
###############################################################################

use RRDs;

my $CSS = <<END;
<!--
.small, TD {
    font-family: Verdana, Arial, Helvetica, sans-serif;
    font-size: 10px;
}
.smallred {
    font-family: Verdana, Arial, Helvetica, sans-serif;
    font-size: 10px;
    color: red;
}
.code {
    font-family: Courier;
    font-size: 10px;
    background-color: silver;
}
.help {
    color: Maroon;
}
-->
END

my $VERSION = '0.3a';
my $DEBUG = 0;

# This one should be configurable
my %colors = ( 'Black'	=> '#000000',
               'Silver'	=> '#C0C0C0',
               'Gray'	=> '#808080',
               'White'	=> '#FFFFFF',
               'Maroon'	=> '#800000',
               'Red'	=> '#FF0000',
               'Purple'	=> '#800080',
               'Fuchsia'=> '#FF00FF',
               'Green'	=> '#008000',
               'Lime'	=> '#00FF00',
               'Olive'	=> '#808000',
               'Yellow'	=> '#FFFF00',
               'Orange' => '#FFA500',
               'Pink'	=> '#FFC0CB',
               'Navy'	=> '#000080',
               'Blue'	=> '#0000FF',
               'Teal'	=> '#008080',
               'Aqua'	=> '#00FFFF' );
my %colorsidx = ();

# Additions require changes to &DRAW()
my @graphtypes = ( 'LINE1', 'LINE2', 'LINE3', 'AREA', 'STACK',
                   'GPRINT', 'COMMENT', 'HRULE', 'VRULE' );

my %goptions = ( 'gTitle'   => '--title',
                 'gVLabel'  => '--vertical-label',
                 'gBase'    => '--base',
                 'gWidth'   => '--width',
                 'gHeight'  => '--height',
                 'gYUp'     => '--upper-limit',
                 'gYLow'    => '--lower-limit',
                 'gFormat'  => '--imgformat');

my $drrawhome =	hr . p({-align=>'right'}, 'Brought to you by ',
                      a({-href=>'http://web.taranis.org/drraw/'}, em('DRRAW')),
                       '(version ' . $VERSION . ')');
                
my @rrdfiles = ();
my %GraphsById = ();
my %TemplatesById = ();
my %DS = ();
my %TMPL = ();

#
# Here's where the fun really starts.
# However, most of the code is in subroutines below.
#

$| = 1;

my $error = cgi_error;
if ($error) {
    print
        header(-status=>$error),
        start_html('Problems'),
        h2('Request not processed'),
        strong($error);
    exit 0;
}

my @pnames = param();
if ( scalar(@pnames) == 0 || defined(param('Browse')) ) {
    #
    # The graph/template browser pages, by default.
    #
    print
        header,
        start_html(-title=>'DRRAW'),
        h1({-align=>'center'}, a({-href=>&MakeURL},
                                 'Draw Round Robin Archives on the Web')),
        hr,
        a({-href=>MakeURL('USERSAID', 'New')},
          img({-src=>'/icons/generic.gif', -border=>0}),
          ' Create a new graph'), br;

    &Indexes_Load;
    if ( defined(param('Browse')) && param('Browse') eq 'AllGraphs' ) {
        print
            a({-href=>MakeURL('Browse','')},
              img({-src=>'/icons/folder.open.gif', -border=>0}),
              ' All Graphs (' . scalar(keys(%GraphsById)) . ')'),
            '<blockquote>';
        my $gid;
        foreach $gid ( sort { $GraphsById{$a} cmp $GraphsById{$b} }
                       keys(%GraphsById) ) {
            print
                a({-href=>MakeURL('Mode', 'view', 'Graph', $gid)},
                  '[View]'), ' ',
                a({-href=>MakeURL('USERSAID', 'Edit', 'Graph', $gid)},
                  '[Edit/Clone]'), ' ',
                a({-href=>MakeURL('USERSAID', 'Delete', 'Graph', $gid)},
                  '[Delete]'), ' ',
                b($GraphsById{$gid}), br;
        }
        print '</blockquote>';
    } else {
        print
            a({-href=>MakeURL('Browse', 'AllGraphs')},
              img({-src=>'/icons/folder.gif', -border=>0}),
              ' All Graphs (' . scalar(keys(%GraphsById)) . ')'), br;
    }

    if ( defined(param('Browse')) && param('Browse') eq 'AllTemplates' ) {
        print
            a({-href=>MakeURL('Browse', '')},
              img({-src=>'/icons/folder.open.gif', -border=>0}),
              ' All Templates (' . scalar(keys(%TemplatesById)) . ')'),
            '<blockquote>',
            start_table;
        &Cache_Load;
        my $silver = 0;
        my $tid;
        foreach $tid ( sort { $TemplatesById{$a}{'Name'}
                              cmp $TemplatesById{$b}{'Name'} }
                       keys(%TemplatesById) ) {
            &TMPLFind($TemplatesById{$tid}{'Filter'},
                      $TemplatesById{$tid}{'Display'});
            print
                Tr({-bgcolor=>($silver++ % 2 == 0) ? '#E0E0E0' : ''},
                   td(a({-href=>MakeURL('Mode', 'view', 'Template', $tid)},
                        '[View]'), ' ',
                      a({-href=>MakeURL('USERSAID', 'Edit', 'Template', $tid)},
                        '[Edit/Clone]'), ' ',
                      a({-href=>MakeURL('USERSAID', 'Delete',
                                        'Template', $tid)},
                        '[Delete]'), ' ',
                      b($TemplatesById{$tid}{'Name'})),
                   td({-align=>'right'}, ' (' . scalar(keys(%TMPL)) . ')'),
                   td(start_form(-method=>'GET'),
                      submit(-name=>'Mode', -value=>'view'),
                      '<input type=hidden name=Template value='. $tid ." />\n",
                      popup_menu(-name=>'Base',
                                 -values=>[sort { $TMPL{$a} cmp $TMPL{$b} }
                                           keys(%TMPL)],
                                 -labels=>\%TMPL),
                      end_form));
        }
        print
            end_table,
            '</blockquote>';
    } else {
        print
            a({-href=>MakeURL('Browse', 'AllTemplates')},
              img({-src=>'/icons/folder.gif', -border=>0}),
              ' All Templates (' . scalar(keys(%TemplatesById)) . ')'), br;
    }

    print
        $drrawhome,
        end_html;
} elsif ( (defined(param('Graph')) || defined(param('Template')) )
          && defined(param('Mode')) ) {
    #
    # Graph Displaying, without any editing..
    #
    if ( param('Mode') eq 'view' ) {
        &Indexes_Load;
        if ( defined(param('Graph'))
             && !defined($GraphsById{param('Graph')}) ) {
            print
                header,
                start_html({-title=>'DRRAW'}),
                h1('Invalid Request.'),
                p('Sorry, the graph you requested (' . param('Graph') 
                  . ') does not appear in the index.');
        } elsif ( defined(param('Template'))
                  && !defined($TemplatesById{param('Template')}) ) {
            print
                header,
                start_html({-title=>'DRRAW'}),
                h1('Invalid Request.'),
                p('Sorry, the template you requested (' . param('Template') 
                  . ') does not appear in the index.');
        } elsif ( defined(param('Template')) && !defined(param('Base')) ) {
            &Cache_Load;
            &TMPLFind($TemplatesById{param('Template')}{'Filter'},
                      $TemplatesById{param('Template')}{'Display'});
            print
                header,
                start_html({-title=>'DRRAW - '
                                . $TemplatesById{param('Template')}{'Name'}}),
                h1($TemplatesById{param('Template')}{'Name'}),
                p({-align=>'center'},
                  start_form({-align=>'center'}, -method=>'GET'),
                '<input type=hidden name=Template value=' . param('Template') . " />\n",
                  popup_menu(-name=>'Base',
                             -values=>[sort { $TMPL{$a} cmp $TMPL{$b} }
                                       keys(%TMPL)],
                             -labels=>\%TMPL),
                  submit(-name=>'Mode', -value=>'view'),
                  end_form);
        } else {
            print
                header;
            my $id;
            if ( defined(param('Graph')) ) {
                $id = 'g' . param('Graph');
                print
                    start_html({-title=>'DRRAW - '
                                    . $GraphsById{param('Graph')},
                                    -head=>meta({-http_equiv=>'Refresh',
                                                 -content=>$vrefresh,
                                                 -url=>self_url()})}),
                    start_table({-width=>'100%', -border=>0}),
                    Tr(td(h1(a({-href=>&MakeURL('Mode', 'view',
                                                'Graph', param('Graph'))},
                               $GraphsById{param('Graph')}))),
                       td({-align=>'right', -valign=>'top'},
                          a({-href=>&MakeURL('Browse', 'AllGraphs')},
                            b('[Home]')),
                          a({-href=>&MakeURL('USERSAID', 'Edit',
                                             'Graph', param('Graph'))},
                            '[Edit]'))),
                    end_table;
            } else {
                &Cache_Load;
                &TMPLFind($TemplatesById{param('Template')}{'Filter'},
                          $TemplatesById{param('Template')}{'Display'});
                $id = 't' . param('Template');
                print
                    start_html({-title=>'DRRAW - '
                            . $TemplatesById{param('Template')}{'Name'},
                                    -head=>meta({-http_equiv=>'Refresh',
                                                 -content=>$vrefresh,
                                                 -url=>self_url()})}),
                    start_table({-width=>'100%', -border=>0}),
                    Tr(td(h1(a({-href=>&MakeURL('Mode', 'view',
                                                'Template',param('Template'))},
                               $TemplatesById{param('Template')}{'Name'})
                             . ': ',
                             a({-href=>&MakeURL('Mode', 'view',
                                                'Template', param('Template'),
                                                'Base', param('Base'))},
                               $TMPL{param('Base')}))),
                       td({-align=>'right', -valign=>'top'},
                          a({-href=>&MakeURL('Browse', 'AllTemplates')},
                            b('[Home]')),
                          a({-href=>&MakeURL('USERSAID', 'Edit',
                                             'Template', param('Template'))},
                            '[Edit]'))),
                    end_table,
                    p({-align=>'center'},
                      start_form({-align=>'center'}, -method=>'GET'),
                      '<input type=hidden name=Template value=' . param('Template') . " />\n",
                      popup_menu(-name=>'Base',
                                 -values=>[sort { $TMPL{$a} cmp $TMPL{$b} }
                                           keys(%TMPL)],
                                 -labels=>\%TMPL),
                      submit(-name=>'Mode', -value=>'view'),
                      end_form);
            }

            my $view = 0;
            print '<p align=center>' if ( defined(param('View')) );
            while ( $view < scalar(@dv_def) ) {
                if ( defined(param('View')) ) {
                    if ( $view == param('View') ) {
                        $view += 1;
                        next;
                    }
                    if ( defined(param('Graph')) ) {
                        print
                            a({-href=>&MakeURL('Mode', 'view',
                                               'Graph', param('Graph'),
                                               'View', $view)},
                              ' [' . $dv_name[$view] . '] ');
                    } else {
                        print
                            a({-href=>&MakeURL('Mode', 'view',
                                               'Template', param('Template'),
                                               'Base', param('Base'),
                                               'View', $view)},
                              ' [' . $dv_name[$view] . '] ');
                    }
                } else {
                    print
                        p({-align=>'center'},
                          a({-href=>MakeURL('Mode', 'view',
                                            ( defined(param('Graph')) )
                                            ? ( 'Graph', param('Graph') )
                                            : ( 'Template', param('Template'),
                                                'Base', param('Base') ),
                                            'View', $view)},
                            img({src=>&GraphURL($id, 
                                                ( defined(param('Base')) ) ?
                                                param('Base') : undef,
                                                $dv_def[$view]),
                                                    align=>'center',
                                                    -border=>0})),
                          br,
                          b($dv_name[$view]));
                }
                $view += 1;
            }

            if ( defined(param('View')) ) {
                print '</p>';

                if ( param('View') >= 0 ) {
                    param('Start', $dv_def[param('View')]);
                    param('End', 'now');
                }
            }

            print
                p({-align=>'center'},
                  start_form({-align=>'center'}),
                  '<input type=hidden name=View value=-1 />',
                  ( defined(param('Graph')) ) ?
                  '<input type=hidden name=Graph value='
                  . param('Graph') . ' />'
                  : '<input type=hidden name=Template value='
                  . param('Template') . ' />'
                  . '<input type=hidden name=Base value='
                  . param('Base') . ' />',
                  'Start: ', textfield(-name=>'Start'),
                  'End: ', textfield(-name=>'End'),
                  submit(-name=>'Mode', -value=>'view'),
                  end_form);

            if ( defined(param('View')) ) {
                print
                    '<p align=center>',
                    img({src=>&GraphURL($id,
                                        ( defined(param('Base')) ) ?
                                        param('Base') : undef,
                                        param('Start'), param('End'))
                             . '&View=' . param('View'),
                             align=>'center', -border=>0}),
                    br;
                if ( param('View') >= 0 ) {
                    print
                        b($dv_name[param('View')]);
                } else {
                    print
                        b('Custom View');
                }
                print
                    '</p>';
            }
        }
        print
            $drrawhome,
            end_html;
    } elsif ( param('Mode') eq 'show' ) {
        my @graph = ( ( defined(param('Graph')) ) ? param('Graph')
                      : param('Template'),
                      ( defined(param('Base')) ) ? param('Base') : undef,
                      param('Start'), param('End') );
        &Graph_Load($graph[0]);
        unlink "${tmp_dir}/${graph[0]}" if ( $graph[0] =~ /^\d+\.\d+$/ );
        # The following were just lost
        param(-name=>'Graph', -value=>$graph[0]) unless ( $graph[0] =~ /^t/ );
        param(-name=>'Template', -value=>$graph[0]) if ( $graph[0] =~ /^t/ );
        param(-name=>'Base', -value=>$graph[1]) if ( defined($graph[1]) );
        param(-name=>'Start', -value=>$graph[2]);
        param(-name=>'End', -value=>$graph[3]);
        &DSLoad;
        if ( $graph[0] =~ /^t/ ) {
            my %tDB;
            my $ds;
            foreach $ds ( sort keys(%DS) ) {
                next if ( param("${ds}_File") eq '' );
                if ( defined($tDB{param("${ds}_File")}) ) {
                    param("${ds}_File", $tDB{param("${ds}_File")});
                } else {
                    die "Bad Template [${ds}]\n"
                        unless ( defined(param("${ds}_Tmpl")));
                    $tDB{param("${ds}_File")} = param("${ds}_File");
                    $tDB{param("${ds}_File")} =~ s/\/\/.*$/\/\//;
                    $tDB{param("${ds}_File")} .= param("${ds}_Tmpl");
                    $tDB{param("${ds}_File")} =~ s/\*/$graph[1]/;
                    param("${ds}_File", $tDB{param("${ds}_File")});
                }
            }
        }
        print header('image/' . lc(param('gFormat')));
        &DRAW(1);
    } else {
        print
            header,
            start_html({-title=>'DRRAW'}),
            h1('Invalid Request.'),
            end_html;
    }
} else {
    #
    # Editing pages
    #
    print
        header,
        start_html(-style=>{-code=>$CSS}, -title=>'DRRAW'),
        h1({-align=>'center'}, a({-href=>&MakeURL},
                                 'Draw Round Robin Archives on the Web')),
        hr;

    # It's all a big form..
    print
        start_form(-method=>'POST');

    # Avoids having to check whether it's defined below..
    param('USERSAID', 'New') unless ( defined(param('USERSAID')) );

    # Validate graph name here so that we can stay in editing mode..
    if ( param('USERSAID') eq 'Save Graph' 
         && param('gTitle') !~ /^(\S| )+$/ ) {
        &Error('Invalid Graph Name: ' . param('gTitle'));
        Delete('USERSAID');
    }
    if ( param('USERSAID') eq 'Save Template' 
         && param('tName') !~ /^(\S| )+$/ ) {
        &Error('Invalid Template Name: ' . param('tName'));
        Delete('USERSAID');
    }

    # New editing session based on an existing graph?
    if ( param('USERSAID') eq 'Edit' ) {
        my ( $user, $graph ) = ( param('USERSAID'), param('Graph') );
        my $template = param('Template');
        &Graph_Load('g' . $graph) if ( defined($graph) );
        &Graph_Load('t' . $template) if ( defined($template) );
        param('USERSAID', $user);
        param('Graph', $graph) if ( defined($graph) );
        param('Template', $template) if ( defined($template) );
    }

    # Deleting a saved graph
    if ( param('USERSAID') eq 'Delete' ) {
        if ( defined(param('Graph')) && param('Graph') =~ /^\d+\.\d+$/ ) {
            unlink "${saved_dir}/g" . param('Graph');
            print
                h1('Graph Deleted!');
        } elsif ( defined(param('Template'))
                  && param('Template') =~ /^\d+\.\d+$/ ) {
            unlink "${saved_dir}/t" . param('Template');
            print
                h1('Template Deleted!');
        } else {
            &Error('Deletion failed.');
        }
    } elsif ( param('USERSAID') eq 'Save Graph'
              || param('USERSAID') eq 'Clone Graph' ) {
    # Saving a graph
        my $gname = time . '.' . $$;
        $gname = param('Graph')
            if ( defined(param('Graph'))
                 && param('USERSAID') eq 'Save Graph' );
        &DSLoad;
        Graph_Save('g' . $gname);
        if (Indexes_Save('g', $gname, param('gTitle'))) {
            print
                h1('Graph Saved!'),
                p('The graph you just saved may be subsequently edited or cloned, or simply viewed at the following address: ',
                  a({-href=>MakeURL('Mode', 'view', 'Graph', $gname)},
                    MakeURL('Mode', 'view', 'Graph', $gname))),
                p(a({-href=>MakeURL('Browse', 'AllGraphs')},
                    'Click here to return to the main page'),
                  '.');
        }
    } elsif ( param('USERSAID') eq 'Save Template'
              || param('USERSAID') eq 'Clone Template' ) {
    # Saving a template
        my $tname = time . '.' . $$;
        $tname = param('Template')
            if ( defined(param('Template'))
                 && param('USERSAID') eq 'Save Template' );
        Graph_Save('t' . $tname);
        if (Indexes_Save('t', $tname, param('tName'), param('tRegex'),
                         param('tNiceRegex'))) {
            print
                h1('Template Saved!'),
                p('The template you just saved may be subsequently edited or cloned, or simply viewed at the following address: ',
                  a({-href=>MakeURL('Mode', 'view', 'Template', $tname)},
                    MakeURL('Mode', 'view', 'Template', $tname))),
                p(a({-href=>MakeURL('Browse', 'AllTemplates')},
                    'Click here to return to the main page'),
                  '.');
        }
    } else {
        # General edition page
        if ( param('USERSAID') eq 'Refresh' ) {
            &DBFind;
        } else {
            &Cache_Load;
        }

        &DSLoad;
        &Sort_Colors_Init;

        my $old = scalar(keys(%DS));

        &DBAdd if ( param('USERSAID') eq 'Add to data sources' );
        if ( scalar(keys(%DS)) > 0 ) {
            param('Code', 'Show') if ( !defined(param('Code')) );
            if ( param('USERSAID') ne 'Add to data sources' ) {
                my $gname = time . "." . $$;
                Graph_Save($gname);
                &DRAW(0);
                print
                    p({-align=>'center'},
                      img({-src=>&GraphURL($gname, undef,
                                           param('Start'), param('End')),
                           -align=>'center', -border=>0})),
                    p({-align=>'center'},
                      'Start: ', textfield(-name=>'Start'),
                      'End: ', textfield(-name=>'End')),
                    p({-align=>'center'},
                      'rrdtool invocation', br,
                      radio_group(-name=>'Code',
                                  -values=>['Show', 'Hide'],
                                  -default=>param('Code')));
            } elsif ( $old == 0 ) {
                print p({-class=>'help'},
                        table({-width=>'70%', -align=>'center'},
                              'From here on, you may do the following:',
                              ul(li('Add more data sources to the graph'),
                                 li('Define graph options'),
                                 li('Configure data sources'),
                                 li('Create a template based on this graph definition'),
                                 li('Save this graph')),
                              'Click any "Update" button to update the graph preview after making changes to the graph options and/or data source configuration.'));
            }

            if ( defined(param('tName')) 
                 || param('USERSAID') eq 'Make Template' ) {
                # 'Template' needs to be remembered
                print
                    '<input type=hidden name=Template value='
                    . param('Template') . " />\n"
                    if ( defined(param('Template')) );

                print
                    p({-align=>'center'},
                      submit(-name=>'USERSAID', -value=>'Clone Graph')),
                    p({-align=>'center'},
                      submit(-name=>'USERSAID', -value=>'Save Template'),
                      ( defined(param('Template')) ) ?
                      submit(-name=>'USERSAID', -value=>'Clone Template') :""),
                      hr;

                if ( param('USERSAID') eq 'Make Template' ) {
                    print p({-class=>'help'},
                            table({-width=>'70%', -align=>'center'},
                                  'A template is simply a graph definition for which the database files are variable.  In other words, a template is defined by selecting database files: ', ul(li(b('Base Regular Expression'), ': This (perl) regular expression will be applied to the list of database files.  This expression must define "$1" (see below)'), li(b('Selection Regular Expression'), ': This (perl) regular expression is applied to "$1" (result of the base expression).  If defined, it should also cause "$1" to be defined.  This second "$1" will be what users see and may choose in the template display menu (rather than the result from the base regular expression)'), li(b('Database File Names'), ': Each database file used by the graph definition must have a name that can be derived from the result of the base expression.  The * character will be replaced by "$1" (result of the base expression)')), 'Note that ', em('drraw'), ' will make a simple attempt to generate the database filename strings automatically, so you should click "Update" after defining the base expression.', b('Any database filename string for which the result does not match the graph definition filename will appear in red')));
                }

                &TMPLFind(param('tRegex'), param('tNiceRegex'));
                &TMPLConfig;
                print hr;
            } else {
                # 'Graph' needs to be remembered
                print
                    '<input type=hidden name=Graph value='
                    . param('Graph') . " />\n"
                    if ( defined(param('Graph')) );

                print
                    p({-align=>'center'},
                      submit(-name=>'USERSAID', -value=>'Save Graph'),
                      ( defined(param('Graph')) ) ?
                      submit(-name=>'USERSAID', -value=>'Clone Graph') : ""),
                    p({-align=>'center'},
                      submit(-name=>'USERSAID', -value=>'Make Template')),
                      hr;
            }

            if ( $old == 0 ) {
                print p({-class=>'help'},
                        table({-width=>'70%', -align=>'center'},
                              'The following table allows configuring graph elements from the data sources you have selected.  Each line allows configuring a single data source and/or CDEF:',
                              ul(li(b('DEL?'), ': Check to remove this line'),
                                 li(b('RRD File / DS'), ': Display the RRD File and Data Source defined.  For "pure CDEFs", this is blank.'),
                                 li(b('RRA'), ': RRA selection for data sources'),
                                 li(b('CDEF'), ': If defined, this will be used to create a CDEF that will be used in place of the data source'),
                                 li(b('Name'), ': Data Source virtual name'),
                                 li(b('Seq'), ': Sequence'),
                                 li(b('Type'), 'Graph element type'),
                                 li(b('Color'), 'Graph element color (if applicable)'),
                                 li(b('Label / Format'), 'Legend label, or format'),
                                 li(b('Additional GPRINTs'), 'For each defined RRA, additional GPRINTs may be automatically generated for the Data Source (or CDEF is defined) and added to the legend.'),
                                 li(b('BR'), 'Whether or not to add a line break (in the legend area) after this element'))));
            }
            &DSConfig;
            print hr;
            &GOptions;
            print hr;
        } else {
            print p({-class=>'help'},
                    table({-width=>'70%', -align=>'center'},
                          'The first step in creating a graph is to choose which data to use.  The table below has a list of all the database files made available (by configuration) to ', em('drraw'), ' from which you can choose individual data source(s) and the associated RRA(s).', br, br, 'Select at least one database file, and one RRA to proceed.'));
        }
        &DBChooser;
    }

    # Okay.. finishing up now...

    print
        end_form,
        $drrawhome;
    
    if ( $DEBUG ) {
        print
            hr,
            &Dump;
    }

    print
        end_html;
}

exit 0;

#
# Loading and saving state
#

sub Cache_Load
{
    if ( scalar(@rrdfiles) > 0 ) {
        &Error("Cache may only be loaded once..\n");
        return;
    }

    if ( -f "${tmp_dir}/rrdfiles" ) {
        if ( time - (stat("${tmp_dir}/rrdfiles"))[9] < 3600 ) {
            open CACHE, "< ${tmp_dir}/rrdfiles"
                or die "Could not load saved cache: $!\n";
            while (<CACHE>) {
                chomp;
                push @rrdfiles, $_;
            }
            close CACHE;
        }
    }

    &DBFind if ( scalar(@rrdfiles) == 0 );
}

sub Cache_Save
{
    if ( !open(CACHE, "> ${tmp_dir}/rrdfiles.$$") ) {
        &Error("Could not save cache: $!\n");
        return;
    }

    my $entry;
    foreach $entry ( @rrdfiles ) {
        print CACHE $entry . "\n";
    }
    close CACHE;
    if ( !rename("${tmp_dir}/rrdfiles.$$", "${tmp_dir}/rrdfiles") ) {
        unlink "${tmp_dir}/rrdfiles.$$";
        &Error("Could not save cache: $!\n");
    }
}

sub Indexes_Load
{
    my $cnt = 0;
    while ( $cnt < 3 ) {
        last if (sysopen(LOCK, "${saved_dir}/LCK.index", &O_WRONLY|&O_EXCL|&O_CREAT));
        sleep 5;
    }
    close LOCK;
    # We try, but force the lock if necessary..

    if ( -f "${saved_dir}/index" ) {
        open INDEX, "< ${saved_dir}/index"
            or die "Could not load saved index: $!\n";
        while (<INDEX>) {
            chomp;
            if ( /^g(\d+\.\d+):(.+)$/ ) {
                $GraphsById{$1} = $2 if ( -f "${saved_dir}/g${1}" );
            } elsif ( /^t(\d+\.\d+):(.+)$/ ) {
                $TemplatesById{$1}{'Name'} = $2 if ( -f "${saved_dir}/t${1}" );
            } elsif ( /^tfr(\d+\.\d+):(.+)$/ ) {
                $TemplatesById{$1}{'Filter'} = $2
                    if ( -f "${saved_dir}/t${1}" );
            } elsif ( /^tdr(\d+\.\d+):(.+)$/ ) {
                $TemplatesById{$1}{'Display'} = $2
                    if ( -f "${saved_dir}/t${1}" );
            } else {
                &Error("Bad index entry: $_\n");
            }
        }
        close INDEX;
    }

    unlink "${saved_dir}/LCK.index";
}

sub Indexes_Save
{
    croak 'Indexes_Save(type, idx, name)'
        if ( scalar(@_) < 3 || scalar(@_) > 5 );
    my ( $type, $idx, $name, $regex, $niceregex ) = ( @_ );

    &Indexes_Load;

    my $cnt = 0;
    while ( $cnt < 3 ) {
        last if (sysopen(LOCK, "${saved_dir}/LCK.index", &O_WRONLY|&O_EXCL|&O_CREAT));
        sleep 5;
    }
    close LOCK;
    # We try, but force the lock if necessary..

    if ( !open(INDEX, "> ${saved_dir}/index") ) {
        unlink "${saved_dir}/LCK.index";
        &Error("Could not save index: $!\n");
        return 0;
    }

    $GraphsById{$idx} = $name if ( $type eq 'g' );
    foreach $idx ( keys(%GraphsById) ) {
        print INDEX 'g' . $idx . ':' . $GraphsById{$idx} . "\n";
    }
    $TemplatesById{$idx}{'Name'} = $name if ( $type eq 't' );
    $TemplatesById{$idx}{'Filter'} = $regex if ( $type eq 't' );
    $TemplatesById{$idx}{'Display'} = $niceregex if ( $type eq 't' );
    foreach $idx ( keys(%TemplatesById) ) {
        print INDEX 't' . $idx . ':' . $TemplatesById{$idx}{'Name'} . "\n";
        print INDEX 'tfr' . $idx . ':' . $TemplatesById{$idx}{'Filter'} . "\n";
        print INDEX 'tdr' . $idx . ':' . $TemplatesById{$idx}{'Display'} ."\n";
    }
    close INDEX;

    unlink "${saved_dir}/LCK.index";
    return 1;
}

# Loading and Saving a Graph (or Template) definition

sub Graph_Load
{
    croak 'Graph_Load(file)' if ( scalar(@_) != 1);
    my ( $graph ) = ( @_ );

    die "Invalid Request: $graph\n" unless ( $graph =~ /^(g|t)*\d+\.\d+$/ );

    if ( $graph =~ /^(g|t)/ ) {
        $graph = $saved_dir . '/' . $graph;
    } else {
        $graph = $tmp_dir . '/' . $graph;
    }

    open(GRAPH, "< ${graph}")
        or die "Could not open graph file \"$graph\": $!\n";;
    restore_parameters(\*GRAPH);
    close GRAPH;

    my @plist = param();
    while ( scalar(@plist) > 0) {
        Delete($plist[0]) if ( $plist[0] ne 'DS'
                               && $plist[0] !~ /^[a-z]+_/
                               && $plist[0] !~ /^(g|t)/ );
        shift @plist;
    }

    param('Code', 'Hide');
}

sub Graph_Save
{
    croak 'Graph_Save(file)' if ( scalar(@_) != 1);
    my ( $graph ) = ( @_ );

    if ( $graph =~ /^(g|t)/ ) {
        $graph = $saved_dir . '/' . $graph;
    } else {
        $graph = $tmp_dir . '/' . $graph;
    }

    if ( open(GRAPH, "> ${graph}") ) {
        save_parameters(\*GRAPH);
        close GRAPH;
    } else {
        &Error("Could not save Graph: $!");
    }
}

# Finding RRD files

sub DBFind
{
    @rrdfiles = ();
    find(\&DBFinder, keys(%rrddirs));
    Cache_Save;
}

sub DBFinder
{
    if ( -f $_ && /^.+\.rrd$/ ) {
        my $dir = $File::Find::dir;
        my $start;
        foreach $start ( keys(%rrddirs) ) {
            $dir =~ s/^${start}\/*//;
            if ( $dir ne $File::Find::dir ) {
                $dir .= '/' unless ( $dir eq '' );
                push @rrdfiles, $start . '//' . $dir . $_;
                return;
            }
        }
        die "Something is wrong in DBFinder...\n";
    }
}

# Lists available RRD files for the user to pick
sub DBChooser
{
    my %pretty;
    my $file;
    foreach $file ( sort(@rrdfiles) ) {
        if ( $file =~ /^(.+)\/\/(.+).rrd$/ ) {
            $pretty{$file} = $rrddirs{$1} . " " . $2;
        } else {
            die "Bad filename in DBChooser: $file\n";
        }
    }

    print
        p({-align=>'center'},
          b(em('Available Database Files')),
          br,
          submit(-name=>'USERSAID',
                 -value=>'Refresh'),
          br,
          scrolling_list(-name=>'db_FILES',
                         -multiple=>'true',
                         -size=>10,
                         -values=>[sort { $pretty{$a} cmp $pretty{$b} }
                                   (keys(%pretty))],
                         -labels=>\%pretty,
                         -default=>[])),
        p({-align=>'center'},
          b('Data Source filter regexp: '),
          textfield(-name=>'db_FILTER',
                    -default=>'',
                    -size=>40),
          br,
          b('Data Source RRA(s): '),
          checkbox_group(-name=>'db_RRA',
                         -values=>[@rranames]),
          br,
          submit(-name=>'USERSAID',
                 -value=>'Add to data sources'));

    # XXX -- should add an option to simply show DS
}

# DS Addition: Validation and Initialization
sub DBAdd
{
    my ( $cf, $file );

    if ( !defined(param('db_RRA')) ) {
        &Error('You must specify at least one RRA to add!');
        return;
    }

    foreach $cf ( param('db_RRA') ) {
        foreach $file ( param('db_FILES') ) {
            my ($start, $step, $DSnames, $data)
                = RRDs::fetch($file, $cf, '-s', 0, '-e', 0);
            my $ds;
            foreach $ds ( @{$DSnames} ) {
                my $filter = param('db_FILTER');
                next if ( $ds !~ /$filter/ );
                &DSNew($file, $ds, $cf);
            }
        }
    }
}

# DS Load:
sub DSLoad
{
    my $seq = 1;
    my $ds;
    foreach $ds ( sort { param("${a}_Seq") <=> param("${b}_Seq") }
                  param('DS') ) {
        if ( defined($DS{$ds}) ) {
            &Error("Discarded duplicate DS definition: $ds");
            next;
        }
        next if ( defined(param("${ds}_DELETE")) );
        # Automatically deduplicate Sequence numbers to be more friendly
        param("${ds}_Seq", $seq++);
        if ( param("${ds}_File") ne '' ) {
            if ( param("${ds}_File") =~ /^(.+)\/\/(.+).rrd$/ ) {
                $DS{$ds} = $rrddirs{$1} . " " . $2;
            } else {
                &Error("Invalid filename for DS \"$ds\": "
                       . param("${ds}_File"));
                next;
            }
        } else {
            $DS{$ds} = '';
            &Error("CDEF ${ds} configured but NOT defined!")
                if ( param("${ds}_CDEF") eq '' );
        }
        param("${ds}_Color", 'White')
            if ( param("${ds}_Type") =~ /(PRINT|COMMENT)/ );
    }
}

# DS Config: Lists chosen DS for the user to configure
sub DSConfig
{
    my $color;
    print
        '<p>',
        start_table({-border=>1,-align=>'center'}),
        caption(em(b('Available Colors'))), '<tr>';
    foreach $color ( sort Sort_Colors (keys(%colors)) ) {
        print "<td bgcolor=" . $colors{$color} . '>';
        if ( (77*hex(substr($colors{$color}, 1, 2))
              + 137*hex(substr($colors{$color}, 3, 2))
              + 29*hex(substr($colors{$color}, 5, 2))) / 256 < 128 ) {
            print '<font color=white>' . b($color) . '</font>';
        } else {
            print b($color);
        }
        print '</td>'
    }
    print
        '</tr>' . end_table;

    my $new = &DSNew('', '', '');
    param("${new}_DELETE", 'Y');

    my $ds;
    foreach $ds ( keys(%DS) ) {
        print
            "<input type=hidden name=DS value=$ds />\n";
    }

    print
        p({-align=>'center'}, submit(-name=>'USERSAID',
                                     -value=>'Update')),
        start_table({-border=>1,-width=>'100%'}),
        caption(b(em('Data Source Configuration'))),
        Tr(th(['DEL' . br . '?',
               'RRD File' . br . 'DS',
               'RRA' . br . 'CDEF',
               'Name' . br . 'Seq',
               'Type', 'Color', 'Label / Format',
               'Additional GPRINTs', 'BR']));

    foreach $ds ( sort { param("${a}_Seq") <=> param("${b}_Seq") }
                  keys(%DS) ) {
        Delete("${ds}_DELETE") unless ( $ds eq $new );
        print
            Tr(td({-align=>'center'},
                  checkbox(-name=>"${ds}_DELETE", -label=>'', -value=>'Y')),
               td($DS{$ds}, br, b(param("${ds}_DS")),
                  hidden("${ds}_File", param("${ds}_File")),
                  hidden("${ds}_DS", param("${ds}_DS"))),
               td(( $DS{$ds} ne '' ) ?
                  popup_menu(-name=>"${ds}_RRA", -class=>'small',
                             -values=>[@rranames],
                             -default=>param("${ds}_RRA")) . br : '',
                  textfield(-name=>"${ds}_CDEF", -class=>'small',
                            -default=>param("${ds}_CDEF"),
                            -size=>11)),
               td(b($ds) . ':' . textfield(-name=>"${ds}_Seq", -class=>'small',
                                           -default=>param("${ds}_Seq"),
                                           -size=>2)),
               td(popup_menu(-name=>"${ds}_Type", -class=>'small',
                             -values=>[@graphtypes],
                             -default=>param("${ds}_Type"))),
               td({-bgcolor=>$colors{param("${ds}_Color")}},
                  popup_menu(-name=>"${ds}_Color", -class=>'small',
                             -values=>[sort Sort_Colors keys(%colors)],
                             -default=>param("${ds}_Color"))),
               td(textfield(-name=>"${ds}_Label", -class=>'small',
                            -default=>param("${ds}_Label"),
                            -size=>15)),
               td(checkbox_group(-name=>"${ds}_XTRAS",
                                 -values=>[@rranames],
                                 -defaults=>param("${ds}_XTRAS"))),
               td({-align=>'center'},
                  checkbox(-name=>"${ds}_BR", -label=>'', -value=>'Y')));
    }

    print
        end_table,
        p({-align=>'center'}, submit(-name=>'USERSAID',
                                     -value=>'Update'));
}

# GOptions: Lists general options for the user to set
sub GOptions
{
    print
        table({-border=>1,-align=>'center'},
              caption(em(b('Graph Options'))),
              '<COLGROUP width="50%" align=right>',
              '<COLGROUP width="50%" align=center>',
              Tr(th({-align=>'center'}, 'Options'),
                 th({-align=>'center'}, 'Values')),
              Tr(td('Graph Title'),
                 td(textfield(-name=>'gTitle', -size=>20,
                              -default=>param('gTitle')))),
              Tr(td('Vertical Label'),
                 td(textfield(-name=>'gVLabel', -size=>20,
                              -default=>param('gVLabel')))),
              Tr(td('Base'),
                 td(popup_menu(-name=>'gBase',
                               -values=>['1000', '1024'],
                               -default=>param('gFormat')))),
              Tr(td('Graph Width'),
                 td(textfield(-name=>'gWidth', -size=>20,
                              -default=>(param('gWidth') ? param('gWidth')
                                         : 500)))),
              Tr(td('Graph Height'),
                 td(textfield(-name=>'gHeight', -size=>20,
                              -default=>(param('gHeight') ? param('gHeight')
                                         : 120)))),
              Tr(td('Upper Limit', br, br, 'Lower Limit', br, br, 'Rigid Boundaries'),
                 td(textfield(-name=>'gYUp', -size=>20,
                              -default=>param('gYUp')), br,
                    textfield(-name=>'gYLow', -size=>20,
                              -default=>param('gYLow')), br,
                    checkbox(-name=>'gRigid', -label=>'',
                             -default=>param('gRigid')))),
              Tr(td('Y Grid'),
                 td(radio_group(-name=>'gYGrid',
                                -values=>['Auto', 'None', 'Alternate', 'MRTG'],
                                -default=>param('gYGrid')))),
              Tr(td('Alternate Autoscale'),
                 td(radio_group(-name=>'gAuto',
                                -values=>['No', 'Yes', 'Max Only'],
                                -default=>param('gAuto')))),
              Tr(td('Logarithmic Auto Scaling'),
                 td(checkbox(-name=>'gLog', -label=>'',
                             -default=>param('gLog')))),
              Tr(td('Image Format'),
                 td(popup_menu(-name=>'gFormat',
                               -values=>['PNG', 'GIF'],
                               -default=>param('gFormat'))))),
              p({-align=>'center'}, submit(-name=>'USERSAID',
                                           -value=>'Update'));
}

# DRAW: Build "rrdtool graph" arguments, and either call it or display them
sub DRAW
{
    croak 'DRAW(image)'	if ( scalar(@_) != 1 );
    my ( $img ) = ( @_ );
    my ( @DEF, @CDEF, @ELEM, @Options ) = ( (), (), (), () );

    my $ds;
    foreach $ds ( sort { param("${a}_Seq") <=> param("${b}_Seq") }
                  keys(%DS) ) {
        push @DEF, join(':', 'DEF',
                        $ds . '=' . param("${ds}_File"),
                        param("${ds}_DS"), param("${ds}_RRA"))
            unless ( param("${ds}_File") eq '' );
        push @CDEF, join(':', 'CDEF',
                         uc($ds) . '=' . param("${ds}_CDEF"))
            if ( param("${ds}_CDEF") ne '' && param("${ds}_Type") !~ /RULE$/ );

        my @xtras = param("${ds}_XTRAS");
        my $gp = scalar(@xtras) - 1;
        my $br = ( defined(param("${ds}_BR")) ) ? '\n' : '';

        if ( param("${ds}_Type") eq 'COMMENT' ) {
            push @ELEM, join(':', param("${ds}_Type"),
                             param("${ds}_Label")
                             . (( $gp == -1 ) ? $br : ''));
        } elsif ( param("${ds}_Type") =~ /PRINT$/ ) {
            push @ELEM, join(':', param("${ds}_Type"),
                             $ds, param("${ds}_RRA"),
                             param("${ds}_Label")
                             . (( $gp == -1 ) ? $br : ''));
        } elsif ( param("${ds}_Type") =~ /RULE$/ ) {
            push @ELEM, join(':', param("${ds}_Type"),
                             param("${ds}_CDEF")
                             . $colors{param("${ds}_Color")},
                             param("${ds}_Label")
                             . (( $gp == -1 ) ? $br : ''));
        } else {
            push @ELEM, join(':', param("${ds}_Type"),
                             (( param("${ds}_CDEF") eq '' ) ? $ds : uc($ds) )
                             . $colors{param("${ds}_Color")},
                             param("${ds}_Label")
                             . (( $gp == -1 ) ? $br : ''));
        }

        my $i = 0;
        while ( $i <= $gp ) {
            push @ELEM, join(':', 'GPRINT',
                             (( param("${ds}_CDEF") eq '' ) ?$ds:uc($ds) ),
                             (param("${ds}_XTRAS"))[$i],
                             $rranames{(param("${ds}_XTRAS"))[$i]}
                             . "\\: %8.2lf%s" . (( $i == $gp ) ? $br : ''));
            $i += 1;
        }
    }

    if ( defined(param('Start')) && param('Start') ne '' ) {
        push @Options, '--start=' . param('Start');
    } else {
        push @Options, '--start=end-86400';
    }
    push @Options, '--end=' . param('End')
        if ( defined(param('End')) && param('End') ne '' );
    my $option;
    foreach $option ( keys(%goptions) ) {
        push @Options, $goptions{$option} . '=' . param("$option")
            if ( param("$option") ne '' );
    }
    push @Options, '--rigid' if ( defined(param('gRigid')) );
    if ( param('gYGrid') eq 'None' ) {
        push @Options, '--y-grid none';
    } elsif ( param('gYGrid') eq 'Alternate' ) {
        push @Options, '--alt-y-grid';
    } elsif ( param('gYGrid') eq 'MRTG' ) {
        push @Options, '--alt-y-mrtg';
    }
    if ( param('gAuto') eq 'Yes' ) {
        push @Options, '--alt-autoscale';
    } elsif ( param('gAuto') eq 'MaxOnly' ) {
        push @Options, '--alt-autoscale-max';
    }
    push @Options, '--logarithmic' if ( defined(param('gLog')) );
    push @Options, '--interlaced';
    push @Options, '--overlay=' . $overlay;

    if ( $img ) {
        RRDs::graph('-', @Options, @DEF, @CDEF, @ELEM);
          print STDERR 'Failed to produce graph: ' . RRDs::error . "\n"
              if ( defined(RRDs::error) );
    } else {
        print
            pre({-class=>'code'}, "rrdtool graph - \\\n "
                . join(" \\\n ", @Options, @DEF, @CDEF, @ELEM))
            if ( defined(param('Code')) && param('Code') eq 'Show' );
    }
}

# GraphURL: Return a graph URL
sub GraphURL
{
    croak 'GraphURL(name, base, [start [, end]])'
        if ( scalar(@_) < 2 || scalar(@_) > 4 );
    my ( $name, $base, $start, $end ) = ( @_ );

    my $query = new CGI;

    $query->delete_all;
    $query->param('Mode', 'show');
    if ( $name !~ /^t/ ) {
        $query->param('Graph', $name);
    } else {
        $query->param('Template', $name);
        $query->param('Base', $base) if ( defined($base) );
    }
    $query->param('Start', $start) if ( defined($start) );
    $query->param('End', $end) if ( defined($end) );

    return $query->self_url();
}

sub TMPLFind
{
    croak 'TMPLFind(filter, display)'
        unless ( scalar(@_) == 0 || scalar(@_) == 2 );
    my ( $ex, $nex ) = ( @_ );

    %TMPL = ();
    foreach ( @rrdfiles ) {
        my $file = $_;
        $file =~ s/.*\/\///;
        if ( $file =~ /$ex/ ) {
            my $result = $1;
            if ( defined($result) ) {
                if ( defined($nex) && $nex ne '' ) {
                    $TMPL{$result} = join(' - ', ($result =~ /$nex/));
                } else {
                    $TMPL{$result} = $result;
                }
            }
        }
    }
}

sub TMPLConfig
{
    print
        p({-align=>'center'}, submit(-name=>'USERSAID',
                                     -value=>'Update')),
        start_table({-border=>1,-align=>'center'},
                    caption(em(b('Template Settings'))),
                    '<COLGROUP width="50%" align=right>',
                    '<COLGROUP width="50%" align=center>'),
        Tr(th({-align=>'center'}, 'Setting'),
           th({-align=>'center'}, 'Values')),
        Tr(td('Template Name'),
           td(textfield(-name=>'tName', -size=>40, -class=>'small',
                        -default=>param('tName')))),
        Tr(td('Base Regular Expression'),
           td(textfield(-name=>'tRegex', -size=>40, -class=>'small',
                        -default=>param('tRegex')))),
        Tr(td('Selection Regular Expression'),
           td(textfield(-name=>'tNiceRegex', -size=>40, -class=>'small',
                        -default=>param('tNiceRegex'))));

    my ( %once, $ds, $base );
    foreach $ds ( sort keys(%DS) ) {
        next if ( param("${ds}_File") eq '' );
        next if ( $once{$DS{$ds}} );
        $once{$DS{$ds}} = 1;
        my $dbname = substr(param("${ds}_File"),
                            2+index(param("${ds}_File"),'//'));
        my $class = 'small';
        if ( scalar(keys(%TMPL)) > 0 ) {
            if ( !defined($base) ) {
                foreach ( keys(%TMPL) ) {
                    $base = $_;
                    my $test = param("${ds}_Tmpl");
                    $test =~ s/\*/$base/;
                    last if ( $test eq $dbname );
                }
            }
            if ( defined($base) ) {
                if ( param("${ds}_Tmpl") eq '' ) {
                    if ( $dbname =~ /(.*)$base(.*)/ ) {
                        param("${ds}_Tmpl", $1 . '*' . $2);
                    } else {
                        $class = 'smallred';
                    }
                } else {
                    my $test = param("${ds}_Tmpl");
                    $test =~ s/\*/$base/;
                    $class = 'smallred'
                        unless ( $test eq $dbname
                                 && $test ne param("${ds}_Tmpl") );
                }
            } else {
                $class = 'smallred';
            }
        }
        print
            Tr(td({-class=>$class}, $dbname),
               td(textfield(-name=>"${ds}_Tmpl", -class=>'small', -size=>40,
                            -default=>param("${ds}_Tmpl"))));
    }

    print
        end_table,
        p({-align=>'center'}, submit(-name=>'USERSAID',
                                     -value=>'Update'));

    if ( defined(param('tRegex')) && param('tRegex') ne '' ) {
        if ( scalar(keys(%TMPL)) == 0 ) {
            &Error("Base Regular Expression produced no match!");
        } else {
            print
                p({-align=>'center'},
                  'There were ' . scalar(keys(%TMPL))
                  . ' match for the Base Regular Expression: ',
                  popup_menu(-name=>'TempPopup', -class=>'small',
                             -values=>[sort(keys(%TMPL))]));

        }
    }
}

#
# Utility functions
#

sub MakeURL
{
    croak 'MakeURL(name1, value1, ...)' unless ( scalar(@_) % 2 == 0 );

    my $query = new CGI;
    $query->delete_all;
    while ( scalar(@_) > 0 ) {
        $query->param(shift @_, shift @_);
    }
    return $query->self_url();
}

# Courtesy of Cliff Miller
sub Sort_Colors_Init
{
    my $color;
    foreach $color ( keys(%colors) ) {
        my $x = hex(substr($colors{$color}, 1, 2)) / 256 - 0.5;
        my $y = hex(substr($colors{$color}, 3, 2)) / 256 - 0.5;
        my $z = hex(substr($colors{$color}, 5, 2)) / 256 - 0.5;
        if ( $x == $y && $y == $z ) {
            $colorsidx{$color} = 300 - hex(substr($colors{$color}, 1, 2));
        } else {
            my $nx = sqrt(2)/2 * ( $x - $y );
            my $ny = sqrt(2)/2 * sqrt(3)/3 * ( $x + $y ) - sqrt(6)/3 * $z;
            $colorsidx{$color} = atan2($ny, $nx);
        }
    }
}

sub Sort_Colors
{
    return $colorsidx{$a} <=> $colorsidx{$b};
}

sub DSNew
{
    croak 'DSNew(file, DSname, CFname)' if ( scalar(@_) != 3);

    my ( $rrdfile, $DSname, $CFname ) = ( @_ );

    my $len;
    my $name = 'a';
    while ( defined($DS{$name}) ) {
        if ( $name =~ /(z+)$/ ) {
            my $zzz = $1;
            $zzz =~ s/z/a/g;
            substr($name, length($name)-length($zzz)) = $zzz;
            if ( length($zzz) < length($name) ) {
                my $chr = substr($name, length($name)-length($zzz)-1, 1);
                substr($name, length($name)-length($zzz)-1, 1) = chr(ord($chr) + 1);
            } else {
                $name .= 'a';
            }
        } else {
            my $chr = substr($name, length($name)-1, 1);
            substr($name, length($name)-1) = chr(ord($chr) + 1);
        }
    }
    param("${name}_File", $rrdfile);
    if ( $rrdfile eq '' ) {
        $DS{$name} = '';
    } elsif ( $rrdfile =~ /^(.+)\/\/(.+).rrd$/ ) {
        $DS{$name} = $rrddirs{$1} . " " . $2;
    } else {
        die "Bad filename index in DSNew: $rrdfile\n";
    }
    param("${name}_DS", $DSname);
    param("${name}_RRA", $CFname);
    param("${name}_Seq", scalar(keys(%DS)));
    param("${name}_Label", "$DSname $CFname");
    param("${name}_CDEF", '');
    param("${name}_Type", 'LINE1');
    param("${name}_Color", (sort Sort_Colors keys(%colors))
          [(param("${name}_Seq") -1) % scalar(keys(%colors))]);
    param("${name}_XTRAS", ());
    param("${name}_BR", 0);
    return $name;
}

sub Error
{
    croak 'Error(text)' if ( scalar(@_) != 1 );

    print
        p(table({-align=>'center',-border=>1, -bgcolor=>'red'},
                Tr(td($_[0]))));
}
